"""Deterministic zero-credential synthetic UPI digital twin.

Generates a fully offline multi-bank UPI transaction corpus with planted
ground-truth cross-bank mule rings. The generator is deterministic for a given
seed and configuration: the same (seed, num_accounts, num_transactions,
num_banks, num_planted_rings) tuple always produces byte-identical output.

Default configuration (matches the master spec):
    50,000 accounts, 350,000 transactions, 4 Dirichlet-skewed banks,
    60 planted ground-truth multi-bank rings, running well under 15s on CPU.

Every account identifier in the corpus is already a contract-format pseudonymous
token ``acc_<32 hex>`` derived with a salted SHA-256 — raw PII never exists here.

Schema (accounts)
    token                 str  ``acc_<hex>`` pseudonymous account token
    bank_id               str  one of A..F
    is_mule               int  1 when the account participates in a planted ring
    hashed_device_id      str  ``dev_<16 hex>`` salted fingerprint (never a raw device id)
    first_ts_epoch        int  first activity
    ground_truth_ring_id  str | None

Schema (transactions)
    tx_id, ts_epoch, from_token, from_bank, to_token, to_bank,
    amount_paise (int), channel (P2P|P2M|TRANSFER|CASH_OUT|UPI_COLLECT),
    is_laundering (int), ground_truth_ring_id (str | None), hashed_device_id
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

BANK_NAMES: dict[str, str] = {
    "A": "SBI",
    "B": "HDFC",
    "C": "ICICI",
    "D": "PNB",
    "E": "AXIS",
    "F": "KOTAK",
}

CHANNELS = ["P2P", "P2M", "TRANSFER", "CASH_OUT", "UPI_COLLECT"]
CHANNEL_WEIGHTS = [0.52, 0.18, 0.16, 0.09, 0.05]

TOPOLOGIES = ["chain", "fan_out", "gather_scatter", "cycle"]

# Per-bank fraud-rate skew targets (PaySim-calibrated: Bank C low ~0.29%, Bank B higher)
BANK_FRAUD_SKEW = {"A": 1.15, "B": 1.45, "C": 0.55, "D": 1.0, "E": 1.1, "F": 0.9}

BASE_TS = 1_760_000_000  # fixed epoch base keeps runs deterministic


def token_for(account_ref: str, salt: bytes = b"fraudmesh-psi-v1") -> str:
    """Contract-format pseudonymous token: ``acc_`` + SHA-256(salt||ref)[:32 hex]."""
    return "acc_" + hashlib.sha256(salt + account_ref.encode()).hexdigest()[:32]


def device_hash(ref: str, salt: bytes = b"fraudmesh-psi-v1") -> str:
    return "dev_" + hashlib.sha256(salt + b"dev:" + ref.encode()).hexdigest()[:16]


@dataclass
class GroundTruthRing:
    ring_id: str
    topology: str
    member_tokens: list[str]
    bank_ids: list[str]
    tx_ids: list[str]
    total_flow_paise: int
    first_ts_epoch: int
    last_ts_epoch: int
    dwell_range_sec: tuple[float, float]
    forwarding_ratio_range: tuple[float, float]
    label: str = "mule_ring"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ring_id": self.ring_id,
            "topology": self.topology,
            "member_tokens": self.member_tokens,
            "bank_ids": self.bank_ids,
            "tx_ids": self.tx_ids,
            "total_flow_paise": self.total_flow_paise,
            "first_ts_epoch": self.first_ts_epoch,
            "last_ts_epoch": self.last_ts_epoch,
            "dwell_range_sec": {
                "min": float(self.dwell_range_sec[0]),
                "max": float(self.dwell_range_sec[1]),
            },
            "forwarding_ratio_range": {
                "min": float(self.forwarding_ratio_range[0]),
                "max": float(self.forwarding_ratio_range[1]),
            },
            "label": self.label,
        }


@dataclass
class TwinDataset:
    accounts: pd.DataFrame
    transactions: pd.DataFrame
    ground_truth_rings: list[GroundTruthRing]
    config: dict[str, Any] = field(default_factory=dict)


def generate_synthetic_twin(
    seed: int = 42,
    num_accounts: int = 50_000,
    num_transactions: int = 350_000,
    num_banks: int = 4,
    num_planted_rings: int = 60,
    dirichlet_alpha: float = 0.5,
    days: int = 30,
) -> TwinDataset:
    """Generate the deterministic synthetic UPI digital twin (CPU, vectorised)."""
    if not 2 <= num_banks <= 6:
        raise ValueError("num_banks must be between 2 and 6")
    rng = np.random.default_rng(seed)
    salt = hashlib.sha256(f"fraudmesh-twin-{seed}".encode()).digest()

    bank_ids = [chr(ord("A") + i) for i in range(num_banks)]

    # --- Dirichlet non-IID account partition across banks (alpha=0.5) -------
    account_share = rng.dirichlet([dirichlet_alpha] * num_banks)
    counts = rng.multinomial(num_accounts, account_share)
    while (counts == 0).any():
        deficit = int(np.argmax(counts == 0))
        surplus = int(np.argmax(counts))
        counts[surplus] -= 1
        counts[deficit] += 1

    account_banks = np.repeat(bank_ids, counts)
    rng.shuffle(account_banks)
    seq = np.arange(num_accounts)
    internal_ids = np.array([f"{b}{i:07d}" for b, i in zip(account_banks, seq)], dtype=object)
    account_tokens = np.array([token_for(i, salt) for i in internal_ids], dtype=object)

    # Device fingerprints: ~70% of accounts carry a device hash; ring members
    # share devices cross-bank (SHARED_DEVICE_CROSS_BANK calibration).
    has_device = rng.random(num_accounts) < 0.7
    device_ids = np.array([device_hash(i, salt) for i in internal_ids], dtype=object)
    device_ids = np.where(has_device, device_ids, None)

    # --- Benign background transactions ------------------------------------
    span = days * 86_400

    # Fraud-skewed per-bank propensities for choosing the originating account
    skew = np.array([BANK_FRAUD_SKEW.get(b, 1.0) for b in account_banks])
    pick_p = skew / skew.sum()
    src_idx = rng.choice(num_accounts, size=num_transactions, p=pick_p)

    dst_idx = rng.integers(0, num_accounts, size=num_transactions)
    mask_self = dst_idx == src_idx
    dst_idx[mask_self] = (dst_idx[mask_self] + 1) % num_accounts

    ts = BASE_TS + rng.integers(0, span, size=num_transactions)
    ts.sort(kind="mergesort")

    # Amounts: lognormal in paise (median ~ ₹450)
    amounts = np.round(np.exp(rng.normal(np.log(45_000), 1.05, size=num_transactions))).astype(np.int64)
    amounts = np.clip(amounts, 100, 5_000_000_00)

    channels = rng.choice(CHANNELS, size=num_transactions, p=CHANNEL_WEIGHTS)
    tx_ids = np.array([f"tx{hashlib.sha256(salt + b'tx:' + str(i).encode()).hexdigest()[:12]}"
                       for i in range(num_transactions)], dtype=object)

    benign = pd.DataFrame(
        {
            "tx_id": tx_ids,
            "ts_epoch": ts,
            "from_token": account_tokens[src_idx],
            "from_bank": account_banks[src_idx],
            "to_token": account_tokens[dst_idx],
            "to_bank": account_banks[dst_idx],
            "amount_paise": amounts,
            "channel": channels,
            "is_laundering": np.zeros(num_transactions, dtype=np.int64),
            "ground_truth_ring_id": np.full(num_transactions, None, dtype=object),
            "hashed_device_id": [device_ids[i] for i in src_idx],
        }
    )

    # --- Planted cross-bank mule rings --------------------------------------
    ring_rows: list[dict[str, Any]] = []
    rings: list[GroundTruthRing] = []
    bank_of_token: dict[str, str] = {}

    accounts_per_ring = rng.integers(3, 9, size=num_planted_rings)

    for r in range(num_planted_rings):
        topology = TOPOLOGIES[r % len(TOPOLOGIES)]
        ring_id = f"gt{hashlib.sha256(salt + b'ring:' + str(r).encode()).hexdigest()[:12]}"
        n_members = int(accounts_per_ring[r])
        if n_members >= num_banks:
            member_bank_cycle = list(bank_ids)
        else:
            member_bank_cycle = list(rng.choice(bank_ids, size=n_members, replace=False))
        member_banks = [member_bank_cycle[i % len(member_bank_cycle)] for i in range(n_members)]
        member_tokens = [token_for(f"{ring_id}:member:{i}", salt) for i in range(n_members)]
        for tok, b in zip(member_tokens, member_banks):
            bank_of_token[tok] = b
        member_devices = [device_hash(f"{ring_id}:dev:{i}", salt) for i in range(max(2, n_members // 2))]

        start = int(BASE_TS + rng.integers(0, span - 20_000))
        dwell = rng.integers(60, 901, size=max(1, n_members))  # 1..15 minutes
        total_flow = int(rng.integers(200_000_00, 900_000_00))  # ₹2L .. ₹9L in paise

        hops: list[tuple[int, int]] = []
        if topology == "chain":
            hops = [(i, i + 1) for i in range(n_members - 1)]
        elif topology == "fan_out":
            hops = [(0, i) for i in range(1, n_members)]
        elif topology == "gather_scatter":
            half = n_members // 2
            hub = half
            hops = [(i, hub) for i in range(hub)] + [(hub, i) for i in range(hub + 1, n_members)]
        else:  # cycle
            hops = [(i, (i + 1) % n_members) for i in range(n_members)]

        hop_amounts: list[int] = []
        hop_ratios: list[float] = []
        ts_cursor = start
        dwell_obs: list[float] = []
        tx_ids_ring: list[str] = []

        # Victim funding: a benign payer funds the entry account shortly before
        # the chain starts (realistic mule genesis; not part of the ring itself).
        victim_idx = int(rng.integers(0, num_accounts))
        victim = account_tokens[victim_idx]
        victim_bank = account_banks[victim_idx]
        victim_ts = start - int(rng.integers(30, 301))
        ring_rows.append(
            {
                "tx_id": f"tx{hashlib.sha256(salt + ring_id.encode() + b'victim').hexdigest()[:12]}",
                "ts_epoch": victim_ts,
                "from_token": victim,
                "from_bank": victim_bank,
                "to_token": member_tokens[0],
                "to_bank": member_banks[0],
                "amount_paise": total_flow,
                "channel": "P2P",
                "is_laundering": 0,
                "ground_truth_ring_id": None,
                "hashed_device_id": None,
            }
        )

        n_out_from_entry = max(1, sum(1 for u, _ in hops if u == 0))
        for hop_idx, (u, v) in enumerate(hops):
            ratio = float(rng.uniform(0.85, 1.0))  # 85-100% forwarding
            hop_ratios.append(ratio)
            if hop_idx == 0:
                amt = total_flow if topology != "fan_out" else int(total_flow * ratio / n_out_from_entry)
            elif topology == "fan_out" and u == 0:
                amt = int(total_flow * ratio / n_out_from_entry)
            elif topology == "gather_scatter":
                # hub forwards ~ratio of everything it gathered, split over out-hops
                n_out = max(1, sum(1 for a, _b in hops if a == u))
                gathered = sum(hop_amounts[i] for i, (a, b) in enumerate(hops) if b == u) or total_flow
                amt = int(gathered * ratio / n_out)
            else:
                amt = max(100, int(round(hop_amounts[-1] * ratio)))
            hop_amounts.append(amt)
            d = int(dwell[hop_idx % len(dwell)])
            dwell_obs.append(float(d))
            ts_cursor += d
            tx_id = f"tx{hashlib.sha256(salt + ring_id.encode() + str(hop_idx).encode()).hexdigest()[:12]}"
            tx_ids_ring.append(tx_id)
            ring_rows.append(
                {
                    "tx_id": tx_id,
                    "ts_epoch": ts_cursor,
                    "from_token": member_tokens[u],
                    "from_bank": member_banks[u],
                    "to_token": member_tokens[v],
                    "to_bank": member_banks[v],
                    "amount_paise": amt,
                    "channel": "P2P" if hop_idx < len(hops) - 1 else "CASH_OUT",
                    "is_laundering": 1,
                    "ground_truth_ring_id": ring_id,
                    "hashed_device_id": member_devices[hop_idx % len(member_devices)],
                }
            )

        rings.append(
            GroundTruthRing(
                ring_id=ring_id,
                topology=topology,
                member_tokens=member_tokens,
                bank_ids=sorted(set(member_banks)),
                tx_ids=tx_ids_ring,
                total_flow_paise=int(sum(hop_amounts)),
                first_ts_epoch=start,
                last_ts_epoch=ts_cursor,
                dwell_range_sec=(min(dwell_obs), max(dwell_obs)) if dwell_obs else (0.0, 0.0),
                forwarding_ratio_range=(min(hop_ratios), max(hop_ratios)) if hop_ratios else (1.0, 1.0),
            )
        )

    ring_df = pd.DataFrame(ring_rows)

    ring_accounts = pd.DataFrame(
        {
            "token": [t for ring in rings for t in ring.member_tokens],
            "bank_id": [bank_of_token[t] for ring in rings for t in ring.member_tokens],
            "is_mule": 1,
            "hashed_device_id": [None for ring in rings for _ in ring.member_tokens],
            "first_ts_epoch": [ring.first_ts_epoch for ring in rings for _ in ring.member_tokens],
            "ground_truth_ring_id": [ring.ring_id for ring in rings for _ in ring.member_tokens],
        }
    )

    accounts_df = pd.DataFrame(
        {
            "token": account_tokens,
            "bank_id": account_banks,
            "is_mule": np.zeros(num_accounts, dtype=np.int64),
            "hashed_device_id": device_ids,
            "first_ts_epoch": np.full(num_accounts, BASE_TS, dtype=np.int64),
            "ground_truth_ring_id": np.full(num_accounts, None, dtype=object),
        }
    )
    accounts_df = pd.concat([accounts_df, ring_accounts], ignore_index=True)

    transactions = pd.concat([benign, ring_df], ignore_index=True)
    transactions = transactions.sort_values("ts_epoch", kind="mergesort").reset_index(drop=True)

    config = {
        "seed": seed,
        "num_accounts": int(len(accounts_df)),
        "num_transactions": int(len(transactions)),
        "num_banks": num_banks,
        "dirichlet_alpha": dirichlet_alpha,
        "planted_rings": num_planted_rings,
        "bank_account_counts": {b: int((accounts_df["bank_id"] == b).sum()) for b in bank_ids},
    }
    return TwinDataset(accounts=accounts_df, transactions=transactions, ground_truth_rings=rings, config=config)
