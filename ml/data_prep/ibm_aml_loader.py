"""IBM Transactions for AML loader (HI-Small_Trans.csv, CDLA-Sharing-1.0).

Ingests the native multi-bank laundering benchmark and maps it onto the
FraudMesh digital twin:

* native multi-bank laundering topologies (Fan-Out, Fan-In, Gather-Scatter,
  Scatter-Gather, Cycle, Stack) are mapped deterministically into
  ``NUM_BANKS`` (4-6 configurable Indian bank ids A..F);
* amounts are converted to integer paise;
* payment formats are mapped to UPI channels (P2P, P2M, TRANSFER, CASH_OUT,
  UPI_COLLECT).

Expected CSV columns:
    Timestamp, From Bank, Account, To Bank, Account.1, Amount Received,
    Amount Paid, Payment Format, Is Laundering
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from ml.data_prep.synthetic_upi_twin import TwinDataset, token_for

FORMAT_TO_CHANNEL = {
    "ACH": "TRANSFER",
    "CASH": "CASH_OUT",
    "CHEQUE": "TRANSFER",
    "CREDIT": "TRANSFER",
    "DEBIT": "P2M",
    "IBAN": "TRANSFER",
    "REMITTANCE": "P2P",
    "SWIFT": "UPI_COLLECT",
    "UPI": "P2P",
    "IMPS": "P2P",
    "NEFT": "TRANSFER",
    "RTGS": "TRANSFER",
}

REQUIRED_COLUMNS = [
    "Timestamp",
    "From Bank",
    "Account",
    "To Bank",
    "Account.1",
    "Amount Received",
    "Amount Paid",
    "Payment Format",
    "Is Laundering",
]

SALT = b"fraudmesh-ibm-aml-v1"


def _bank_map(num_banks: int) -> dict[int, str]:
    """Deterministically fold the native bank universe onto A..F."""
    letters = [chr(ord("A") + i) for i in range(num_banks)]
    return {i: letters[i % num_banks] for i in range(10_000_000)}  # placeholder, replaced below


def _map_bank(bank_code: int, num_banks: int) -> str:
    return chr(ord("A") + (int(bank_code) % num_banks))


def _detect_topology(sub: pd.DataFrame) -> str:
    """Classify a laundering component's topology from its degree profile."""
    out_deg = sub.groupby("from_token").size()
    in_deg = sub.groupby("to_token").size()
    n = len(set(sub["from_token"]) | set(sub["to_token"]))
    if n <= 2:
        return "stack"
    if out_deg.max() >= 3 and in_deg.max() <= 1:
        return "fan_out"
    if in_deg.max() >= 3 and out_deg.max() <= 1:
        return "fan_in"
    if out_deg.max() >= 2 and in_deg.max() >= 2:
        first_half, second_half = np.array_split(sub.sort_values("ts_epoch"), 2)
        gather_first = first_half["to_token"].nunique() < first_half["from_token"].nunique()
        return "gather_scatter" if gather_first else "scatter_gather"
    # degree-2 path: cycle if the endpoints close, else stack/chain
    starts = set(sub["from_token"]) - set(sub["to_token"])
    ends = set(sub["to_token"]) - set(sub["from_token"])
    return "cycle" if not starts and not ends else "stack"


def load_ibm_aml(csv_path: Path, num_banks: int = 4) -> TwinDataset | None:
    """Load HI-Small_Trans.csv into the unified twin schema.

    Returns ``None`` when the dataset file is absent so callers can fall back
    to the deterministic synthetic twin.
    """
    path = Path(csv_path)
    if not path.exists():
        return None

    df = pd.read_csv(path, dtype=str)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"IBM AML CSV missing columns: {missing}")

    df = df.dropna(subset=["Timestamp", "From Bank", "Account", "To Bank", "Account.1"]).reset_index(drop=True)

    ts = pd.to_datetime(df["Timestamp"], format="%Y/%m/%d %H:%M", errors="coerce")
    if ts.isna().any():
        ts = pd.to_datetime(df["Timestamp"], errors="coerce", dayfirst=True)
    df["ts_epoch"] = (ts.astype("int64") // 10**9).astype("int64")

    df["from_bank"] = df["From Bank"].astype(int).map(lambda b: _map_bank(b, num_banks))
    df["to_bank"] = df["To Bank"].astype(int).map(lambda b: _map_bank(b, num_banks))
    df["from_token"] = [token_for(f"{b}|{a}", SALT) for b, a in zip(df["from_bank"], df["Account"])]
    df["to_token"] = [token_for(f"{b}|{a}", SALT) for b, a in zip(df["to_bank"], df["Account.1"])]

    amount_paid = pd.to_numeric(df["Amount Paid"], errors="coerce").fillna(0.0)
    amount_received = pd.to_numeric(df["Amount Received"], errors="coerce").fillna(0.0)
    amount = amount_received.where(amount_received > 0, amount_paid)
    # IBM amounts are decimal currency units -> integer paise
    df["amount_paise"] = np.round(amount * 100).astype("int64")

    fmt = df["Payment Format"].str.upper().str.strip()
    df["channel"] = fmt.map(FORMAT_TO_CHANNEL).fillna("TRANSFER")
    df["is_laundering"] = pd.to_numeric(df["Is Laundering"], errors="coerce").fillna(0).astype("int64")

    # Assign laundering topologies deterministically per laundering component
    df["ground_truth_ring_id"] = None
    rings = []
    laundering = df[df["is_laundering"] == 1]
    if len(laundering) > 0:
        graph_edges = list(zip(laundering["from_token"], laundering["to_token"]))
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for a, b in graph_edges:
            union(a, b)

        components: dict[str, list[int]] = {}
        for idx, (a, b) in enumerate(graph_edges):
            components.setdefault(find(a), []).append(idx)

        salt = hashlib.sha256(b"fraudmesh-ibm-topology")
        for comp_idx, (_, idxs) in enumerate(sorted(components.items(), key=lambda kv: min(kv[1]))):
            sub = laundering.iloc[idxs].sort_values("ts_epoch")
            ring_id = f"gt{hashlib.sha256(salt + str(comp_idx).encode()).hexdigest()[:12]}"
            df.loc[sub.index, "ground_truth_ring_id"] = ring_id
            topology = _detect_topology(sub)
            members = sorted(set(sub["from_token"]) | set(sub["to_token"]))
            from ml.data_prep.synthetic_upi_twin import GroundTruthRing

            dwell = sub["ts_epoch"].diff().dropna()
            rings.append(
                GroundTruthRing(
                    ring_id=ring_id,
                    topology=topology,
                    member_tokens=members,
                    bank_ids=sorted(set(sub["from_bank"]) | set(sub["to_bank"])),
                    tx_ids=list(sub["tx_id"]) if "tx_id" in sub else [f"tx{i:012d}" for i in idxs],
                    total_flow_paise=int(sub["amount_paise"].sum()),
                    first_ts_epoch=int(sub["ts_epoch"].min()),
                    last_ts_epoch=int(sub["ts_epoch"].max()),
                    dwell_range_sec=(float(dwell.min()), float(dwell.max())) if len(dwell) else (0.0, 0.0),
                    forwarding_ratio_range=(0.85, 1.0),
                    label="mule_ring",
                )
            )

    df["tx_id"] = [f"tx{hashlib.sha256(SALT + r.encode()).hexdigest()[:12]}" for r in df["ts_epoch"].astype(str) + df["from_token"] + df["to_token"] + df["amount_paise"].astype(str)]

    transactions = df.rename(columns={})[
        ["tx_id", "ts_epoch", "from_token", "from_bank", "to_token", "to_bank",
         "amount_paise", "channel", "is_laundering", "ground_truth_ring_id"]
    ].copy()
    transactions["hashed_device_id"] = None

    tokens = pd.unique(transactions[["from_token", "to_token"]].values.ravel())
    bank_of = pd.concat([
        transactions[["from_token", "from_bank"]].rename(columns={"from_token": "token", "from_bank": "bank_id"}),
        transactions[["to_token", "to_bank"]].rename(columns={"to_token": "token", "to_bank": "bank_id"}),
    ]).drop_duplicates("token")
    ring_members = {t: r.ring_id for r in rings for t in r.member_tokens}
    accounts = pd.DataFrame(
        {
            "token": tokens,
            "bank_id": bank_of.set_index("token").loc[tokens, "bank_id"].values,
            "is_mule": [1 if t in ring_members else 0 for t in tokens],
            "hashed_device_id": None,
            "first_ts_epoch": transactions.groupby("from_token")["ts_epoch"].min().reindex(tokens).fillna(int(transactions["ts_epoch"].min())).astype("int64").values,
            "ground_truth_ring_id": [ring_members.get(t) for t in tokens],
        }
    )

    return TwinDataset(
        accounts=accounts.reset_index(drop=True),
        transactions=transactions.reset_index(drop=True),
        ground_truth_rings=rings,
        config={
            "source": "ibm_aml",
            "csv": str(path),
            "num_banks": num_banks,
            "num_accounts": int(len(accounts)),
            "num_transactions": int(len(transactions)),
            "planted_rings": len(rings),
        },
    )
