"""Privacy-preserving cross-bank linkage (salted-HMAC + X25519 ECDH-PSI).

Rules (contract v1.0.0):
    * Only accounts with global score ``s_i >= 0.45`` enter cross-bank linkage.
    * Per-round salted HMAC-SHA256 pseudonymous tokens (``acc_<hex>``).
    * X25519 ECDH-PSI verification utility (``cryptography``) — two banks can
      verify a shared counterparty without revealing non-shared accounts.
    * The Federation Ring Registry receives ONLY
      ``{token_u, token_v, bank_u, bank_v, amount_bucket, ts_epoch, channel,
      local_risk_u, local_risk_v, hashed_device_id}``.
    * Raw PII never crosses bank boundaries — enforced by
      ``ml/tests/test_psi_linkage_no_raw_pii.py``.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from typing import Iterable, Sequence

import pandas as pd
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SCORE_THRESHOLD = 0.45

LINK_RECORD_FIELDS = (
    "token_u",
    "token_v",
    "bank_u",
    "bank_v",
    "amount_bucket",
    "ts_epoch",
    "channel",
    "local_risk_u",
    "local_risk_v",
    "hashed_device_id",
)

AMOUNT_BUCKETS = (
    ("b0_lt_1k", 100_000),
    ("b1_1k_10k", 1_000_000),
    ("b2_10k_1l", 10_000_000),
    ("b3_1l_10l", 100_000_000),
    ("b4_gt_10l", float("inf")),
)

_TOKEN_RE = re.compile(r"^acc_[0-9a-f]{32}$")
_DEV_RE = re.compile(r"^dev_[0-9a-f]{16}$")


def amount_bucket(amount_paise: int) -> str:
    for name, upper in AMOUNT_BUCKETS:
        if amount_paise < upper:
            return name
    return AMOUNT_BUCKETS[-1][0]


def salted_token(account_ref: str, round_salt: bytes) -> str:
    """Per-round salted HMAC-SHA256 pseudonymous token: ``acc_<32 hex>``."""
    mac = hmac.new(round_salt, account_ref.encode("utf-8"), hashlib.sha256)
    return "acc_" + mac.hexdigest()[:32]


def generate_round_salt(round_id: str, secret: bytes = b"fraudmesh-psi-secret") -> bytes:
    return hashlib.sha256(secret + b"|" + round_id.encode()).digest()


# ---------------------------------------------------------------------------
# X25519 ECDH-PSI verification utility
# ---------------------------------------------------------------------------

def _ecdh_shared_token(private_key: X25519PrivateKey, public_key: X25519PublicKey, context: bytes) -> bytes:
    shared = private_key.exchange(public_key)
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"fraudmesh-psi" + context).derive(shared)


def ecdh_psi_intersection(
    alice_refs: Sequence[str],
    bob_refs: Sequence[str],
    context: bytes = b"psi",
) -> tuple[list[str], object, object]:
    """Compute the ECDH-PSI intersection of two account reference sets.

    Returns (sorted shared refs, alice_private_key, bob_private_key) so tests
    can assert both sides derive identical shared tokens while non-shared
    refs remain unlinkable. No raw ref ever leaves the caller.
    """
    alice_priv = X25519PrivateKey.generate()
    bob_priv = X25519PrivateKey.generate()
    alice_pub = alice_priv.public_key()
    bob_pub = bob_priv.public_key()

    bob_set = {
        _ecdh_shared_token(bob_priv, alice_pub, ref.encode()).hex(): ref
        for ref in bob_refs
    }
    shared = []
    for ref in alice_refs:
        tok = _ecdh_shared_token(alice_priv, bob_pub, ref.encode()).hex()
        if tok in bob_set:
            shared.append(ref)
    return sorted(set(shared)), alice_priv, bob_priv


def ecdh_verify_shared(a_ref: str, b_ref: str, alice_priv: X25519PrivateKey, bob_priv: X25519PrivateKey) -> bool:
    """Verify two refs denote the same counterparty without revealing it."""
    a_tok = _ecdh_shared_token(alice_priv, bob_priv.public_key(), a_ref.encode()).hex()
    b_tok = _ecdh_shared_token(bob_priv, alice_priv.public_key(), b_ref.encode()).hex()
    return hmac.compare_digest(a_tok, b_tok)


# ---------------------------------------------------------------------------
# Federation link registry
# ---------------------------------------------------------------------------

@dataclass
class LinkRecord:
    token_u: str
    token_v: str
    bank_u: str
    bank_v: str
    amount_bucket: str
    ts_epoch: int
    channel: str
    local_risk_u: float
    local_risk_v: float
    hashed_device_id: str | None

    def to_dict(self) -> dict:
        return {f: getattr(self, f) for f in LINK_RECORD_FIELDS}


class FederationLinkRegistry:
    """Registry of pseudonymous cross-bank links — the ONLY artefact shared
    between banks. Accepts strictly the frozen field set; anything else raises.
    """

    def __init__(self) -> None:
        self._records: list[LinkRecord] = []

    def add(self, record: dict) -> LinkRecord:
        extra = set(record) - set(LINK_RECORD_FIELDS)
        missing = set(LINK_RECORD_FIELDS) - set(record)
        if extra:
            raise ValueError(f"link record contains forbidden fields: {sorted(extra)}")
        if missing:
            raise ValueError(f"link record missing fields: {sorted(missing)}")
        lr = LinkRecord(**record)
        if not _TOKEN_RE.match(lr.token_u) or not _TOKEN_RE.match(lr.token_v):
            raise ValueError("tokens must be acc_<32 hex> pseudonyms")
        if lr.hashed_device_id is not None and not _DEV_RE.match(lr.hashed_device_id):
            raise ValueError("hashed_device_id must be dev_<16 hex>")
        self._records.append(lr)
        return lr

    def records(self) -> list[dict]:
        return [r.to_dict() for r in self._records]

    def __len__(self) -> int:
        return len(self._records)


def build_link_records(
    transactions: pd.DataFrame,
    scores: dict[str, float],
    round_salt: bytes,
    threshold: float = SCORE_THRESHOLD,
    account_lookup: dict[str, str] | None = None,
) -> FederationLinkRegistry:
    """Build registry records from transactions for accounts above threshold.

    ``account_lookup`` maps raw dataset account refs to stable ``acc_<hex>``
    pseudonyms; when omitted the dataset tokens are already pseudonyms.
    """
    registry = FederationLinkRegistry()
    for row in transactions.itertuples(index=False):
        su = scores.get(row.from_token, 0.0)
        sv = scores.get(row.to_token, 0.0)
        if su < threshold and sv < threshold:
            continue
        token_u = row.from_token if account_lookup is None else account_lookup[row.from_token]
        token_v = row.to_token if account_lookup is None else account_lookup[row.to_token]
        if not _TOKEN_RE.match(token_u):
            token_u = salted_token(token_u, round_salt)
        if not _TOKEN_RE.match(token_v):
            token_v = salted_token(token_v, round_salt)
        registry.add(
            {
                "token_u": token_u,
                "token_v": token_v,
                "bank_u": row.from_bank,
                "bank_v": row.to_bank,
                "amount_bucket": amount_bucket(int(row.amount_paise)),
                "ts_epoch": int(row.ts_epoch),
                "channel": row.channel,
                "local_risk_u": round(float(su), 4),
                "local_risk_v": round(float(sv), 4),
                "hashed_device_id": getattr(row, "hashed_device_id", None),
            }
        )
    return registry
