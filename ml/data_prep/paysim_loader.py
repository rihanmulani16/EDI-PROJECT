"""PaySim loader (CC BY-SA 4.0) — survey continuity benchmark.

Ingests PaySim columns (step, type, amount, nameOrig, oldbalanceOrg,
newbalanceOrig, nameDest, oldbalanceDest, newbalanceDest, isFraud) and
reproduces the FraudMesh digital twin requirements:

* accounts are partitioned non-IID across banks with a Dirichlet
  distribution (``alpha = 0.5``), reproducing real fraud-rate skew across
  institutions (low-fraud Bank C ~0.29% vs higher-fraud Bank B);
* synthetic labelled cross-bank mule chains (chain, fan_out,
  gather_scatter, cycle) are injected with 1-15 min dwell times and
  85-100% forwarding ratios as known ``ground_truth`` rings.

When the PaySim CSV is absent the hybrid pipeline falls back to the
deterministic synthetic twin (which implements the same rules natively).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from ml.data_prep.synthetic_upi_twin import (
    BANK_FRAUD_SKEW,
    GroundTruthRing,
    TwinDataset,
    device_hash,
    generate_synthetic_twin,
    token_for,
)

SALT = b"fraudmesh-paysim-v1"

REQUIRED_COLUMNS = [
    "step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig",
    "nameDest", "oldbalanceDest", "newbalanceDest", "isFraud",
]

TYPE_TO_CHANNEL = {
    "CASH_OUT": "CASH_OUT",
    "CASH_IN": "P2M",
    "DEBIT": "P2M",
    "PAYMENT": "P2P",
    "TRANSFER": "TRANSFER",
}


def _dirichlet_bank_assignment(
    tokens: list[str], fraud_flags: np.ndarray, num_banks: int, alpha: float, rng: np.random.Generator
) -> dict[str, str]:
    """Non-IID Dirichlet partition with fraud-rate skew across banks."""
    bank_ids = [chr(ord("A") + i) for i in range(num_banks)]
    # Fraud-skewed pools: fraudulent accounts concentrate in high-skew banks
    skew = np.array([BANK_FRAUD_SKEW.get(b, 1.0) for b in bank_ids], dtype=float)

    proportions = rng.dirichlet([alpha] * num_banks)
    proportions = proportions * skew
    proportions = proportions / proportions.sum()
    counts = rng.multinomial(len(tokens), proportions)
    while (counts == 0).any() and counts.max() > 1:
        deficit = int(np.argmax(counts == 0))
        surplus = int(np.argmax(counts))
        counts[surplus] -= 1
        counts[deficit] += 1

    assignment: dict[str, str] = {}
    order = np.argsort(-fraud_flags, kind="mergesort")  # place fraud first in high-skew banks
    cursor = 0
    # Fill banks proportionally to skew
    fill = np.argsort(-counts)
    for b_idx in fill:
        for _ in range(int(counts[b_idx])):
            if cursor >= len(order):
                break
            assignment[tokens[order[cursor]]] = bank_ids[b_idx]
            cursor += 1
    for t in tokens:
        assignment.setdefault(t, bank_ids[0])
    return assignment


def _inject_mule_chains(
    rng: np.random.Generator,
    num_rings: int,
    bank_of: dict[str, str],
    base_ts: int,
) -> tuple[pd.DataFrame, list[GroundTruthRing]]:
    """Inject labelled cross-bank mule chains with 1-15 min dwell and 85-100% forwarding."""
    rows: list[dict] = []
    rings: list[GroundTruthRing] = []
    topologies = ["chain", "fan_out", "gather_scatter", "cycle"]
    bank_ids = sorted(set(bank_of.values()))

    for r in range(num_rings):
        topology = topologies[r % len(topologies)]
        ring_id = f"gt{hashlib.sha256(SALT + b'ring:' + str(r).encode()).hexdigest()[:12]}"
        n = int(rng.integers(3, 9))
        banks = [bank_ids[(r + i) % len(bank_ids)] for i in range(n)]
        members = [token_for(f"{ring_id}:member:{i}", SALT) for i in range(n)]
        for tok, b in zip(members, banks):
            bank_of[tok] = b
        if topology == "chain":
            hops = [(i, i + 1) for i in range(n - 1)]
        elif topology == "fan_out":
            hops = [(0, i) for i in range(1, n)]
        elif topology == "gather_scatter":
            hub = n // 2
            hops = [(i, hub) for i in range(hub)] + [(hub, i) for i in range(hub + 1, n)]
        else:
            hops = [(i, (i + 1) % n) for i in range(n)]

        ts_cursor = int(base_ts + rng.integers(0, 600_000))
        amount = int(rng.integers(150_000_00, 800_000_00))
        dwell_obs: list[float] = []
        ratios: list[float] = []
        tx_ids: list[str] = []
        for hop_idx, (u, v) in enumerate(hops):
            ratio = float(rng.uniform(0.85, 1.0))
            ratios.append(ratio)
            amt = amount if hop_idx == 0 else max(100, int(round(rows[-1]["amount_paise"] * ratio)))
            d = float(rng.integers(60, 901))  # 1-15 min
            dwell_obs.append(d)
            ts_cursor += int(d)
            tx_id = f"tx{hashlib.sha256(SALT + ring_id.encode() + str(hop_idx).encode()).hexdigest()[:12]}"
            tx_ids.append(tx_id)
            rows.append(
                {
                    "tx_id": tx_id,
                    "ts_epoch": ts_cursor,
                    "from_token": members[u],
                    "from_bank": banks[u],
                    "to_token": members[v],
                    "to_bank": banks[v],
                    "amount_paise": amt,
                    "channel": "P2P" if hop_idx < len(hops) - 1 else "CASH_OUT",
                    "is_laundering": 1,
                    "ground_truth_ring_id": ring_id,
                    "hashed_device_id": device_hash(f"{ring_id}:dev:{hop_idx % 2}", SALT),
                }
            )
        rings.append(
            GroundTruthRing(
                ring_id=ring_id,
                topology=topology,
                member_tokens=members,
                bank_ids=sorted(set(banks)),
                tx_ids=tx_ids,
                total_flow_paise=int(sum(r_["amount_paise"] for r_ in rows[-len(hops):])),
                first_ts_epoch=int(base_ts),
                last_ts_epoch=ts_cursor,
                dwell_range_sec=(min(dwell_obs), max(dwell_obs)),
                forwarding_ratio_range=(min(ratios), max(ratios)),
            )
        )
    return pd.DataFrame(rows), rings


def load_paysim(
    csv_path: Path,
    num_banks: int = 4,
    dirichlet_alpha: float = 0.5,
    num_planted_rings: int = 60,
    seed: int = 42,
    max_rows: int | None = None,
) -> TwinDataset | None:
    """Load PaySim into the unified twin schema; ``None`` when absent."""
    path = Path(csv_path)
    if not path.exists():
        return None

    df = pd.read_csv(path, nrows=max_rows, dtype=str)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"PaySim CSV missing columns: {missing}")

    rng = np.random.default_rng(seed)
    df["amount_paise"] = np.round(pd.to_numeric(df["amount"], errors="coerce").fillna(0) * 100).astype("int64")
    df["ts_epoch"] = (pd.to_numeric(df["step"], errors="coerce").fillna(0).astype("int64") * 3600) + 1_760_000_000
    df["is_laundering"] = pd.to_numeric(df["isFraud"], errors="coerce").fillna(0).astype("int64")
    df["channel"] = df["type"].str.upper().map(TYPE_TO_CHANNEL).fillna("TRANSFER")

    native_tokens = pd.unique(df[["nameOrig", "nameDest"]].values.ravel())
    native_token_map = {n: token_for(n, SALT) for n in native_tokens}
    df["from_token"] = df["nameOrig"].map(native_token_map)
    df["to_token"] = df["nameDest"].map(native_token_map)

    fraud_by_account = (
        df.groupby("from_token")["is_laundering"].max().reindex(list(native_token_map.values())).fillna(0).astype(int)
    )
    bank_of = _dirichlet_bank_assignment(
        list(fraud_by_account.index), fraud_by_account.values, num_banks, dirichlet_alpha, rng
    )
    df["from_bank"] = df["from_token"].map(bank_of)
    df["to_bank"] = df["to_token"].map(bank_of)
    df["ground_truth_ring_id"] = None
    df["hashed_device_id"] = None

    injected, rings = _inject_mule_chains(rng, num_planted_rings, bank_of, base_ts=int(df["ts_epoch"].min()))
    transactions = pd.concat(
        [
            df[["tx_id", "ts_epoch", "from_token", "from_bank", "to_token", "to_bank",
                "amount_paise", "channel", "is_laundering", "ground_truth_ring_id", "hashed_device_id"]],
            injected,
        ],
        ignore_index=True,
    ).sort_values("ts_epoch", kind="mergesort").reset_index(drop=True)
    if "tx_id" not in transactions or transactions["tx_id"].isna().any():
        transactions["tx_id"] = [f"tx{i:012x}" for i in range(len(transactions))]

    ring_members = {t: r.ring_id for r in rings for t in r.member_tokens}
    tokens = pd.unique(transactions[["from_token", "to_token"]].values.ravel())
    first_ts = transactions.groupby("from_token")["ts_epoch"].min()
    accounts = pd.DataFrame(
        {
            "token": tokens,
            "bank_id": [bank_of.get(t, "A") for t in tokens],
            "is_mule": [1 if t in ring_members else 0 for t in tokens],
            "hashed_device_id": [device_hash(t, SALT) if rng.random() < 0.7 else None for t in tokens],
            "first_ts_epoch": [int(first_ts.get(t, int(transactions["ts_epoch"].min()))) for t in tokens],
            "ground_truth_ring_id": [ring_members.get(t) for t in tokens],
        }
    )

    return TwinDataset(
        accounts=accounts,
        transactions=transactions,
        ground_truth_rings=rings,
        config={
            "source": "paysim",
            "csv": str(path),
            "num_banks": num_banks,
            "dirichlet_alpha": dirichlet_alpha,
            "num_accounts": int(len(accounts)),
            "num_transactions": int(len(transactions)),
            "planted_rings": len(rings),
        },
    )


def synthetic_fallback(**kwargs) -> TwinDataset:
    """Fall back to the deterministic synthetic twin with identical semantics."""
    return generate_synthetic_twin(**kwargs)
