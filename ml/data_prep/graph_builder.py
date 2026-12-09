"""Isolated per-bank PyG graph construction.

Each bank only ever sees its **local** subgraph: nodes are the bank's own
accounts plus *boundary stubs* for external counterparties (the bank knows its
own customer transacted with an external account, but the stub carries no
remote internal detail — this mirrors the ExternalCounterpartyStub privacy
model of the contract). Cross-bank account data never leaves the local graph:
stub node ids stay inside the local ``BankGraph`` and are never federated.

Frozen feature layout (contract v1.0.0):
    12 node features:
        in_degree_log, out_degree_log, total_in_paise_log, total_out_paise_log,
        flow_through_ratio, median_dwell_sec_norm, velocity_1h_peak,
        velocity_24h_mean, new_payee_ratio, round_amount_ratio,
        cross_bank_edge_ratio, cash_out_terminal_flag
    6 edge features:
        amount_paise_log, time_since_prev_inflow_sec_norm, is_cross_bank,
        channel_encoded, is_round_amount, is_new_payee

``data.train_mask`` marks the bank's own accounts (stubs are never trained on
and never receive loss).
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data

NODE_FEATURE_NAMES = [
    "in_degree_log",
    "out_degree_log",
    "total_in_paise_log",
    "total_out_paise_log",
    "flow_through_ratio",
    "median_dwell_sec_norm",
    "velocity_1h_peak",
    "velocity_24h_mean",
    "new_payee_ratio",
    "round_amount_ratio",
    "cross_bank_edge_ratio",
    "cash_out_terminal_flag",
]

EDGE_FEATURE_NAMES = [
    "amount_paise_log",
    "time_since_prev_inflow_sec_norm",
    "is_cross_bank",
    "channel_encoded",
    "is_round_amount",
    "is_new_payee",
]

CHANNEL_TO_CODE = {"P2P": 0, "P2M": 1, "TRANSFER": 2, "CASH_OUT": 3, "UPI_COLLECT": 4}

LOG_PSCALE = 10.0        # log10(1+paise) / 10 clipped to [0,1]
DWELL_NORM = 86_400.0    # dwell seconds normalised by 24h
VELOCITY_1H_NORM = 10.0  # 10 tx/hour saturates the feature
VELOCITY_24H_NORM = 20.0  # 20 tx/day saturates the feature
ROUND_UNIT_PAISE = 10_000  # round amount = multiple of ₹100


@dataclass
class BankGraph:
    bank_id: str
    data: Data
    token_list: list[str]
    stub_list: list[str] = field(default_factory=list)
    feature_names: list[str] = field(default_factory=lambda: list(NODE_FEATURE_NAMES))
    edge_feature_names: list[str] = field(default_factory=lambda: list(EDGE_FEATURE_NAMES))

    @property
    def n_accounts(self) -> int:
        return len(self.token_list)


def _log_norm(values: np.ndarray, scale: float = LOG_PSCALE) -> np.ndarray:
    return np.clip(np.log10(1.0 + np.maximum(values, 0.0)) / scale, 0.0, 1.0)


def build_bank_graphs(
    accounts: pd.DataFrame,
    transactions: pd.DataFrame,
    min_degree: int = 1,
) -> dict[str, BankGraph]:
    """Build one isolated :class:`torch_geometric.data.Data` per bank."""
    graphs: dict[str, BankGraph] = {}
    tx = transactions.sort_values("ts_epoch", kind="mergesort").reset_index(drop=True)

    for bank_id in sorted(accounts["bank_id"].unique()):
        bank_accounts = accounts[accounts["bank_id"] == bank_id].copy()
        local_tokens = sorted(bank_accounts["token"].unique())
        if len(local_tokens) < 2:
            continue

        # Edges visible to this bank: any tx where its own account participates
        visible = tx[(tx["from_bank"] == bank_id) | (tx["to_bank"] == bank_id)].copy()
        if len(visible) == 0:
            continue

        # Boundary stubs: counterparties that are not this bank's own accounts
        # (never trainable, never federated)
        local_set = set(local_tokens)
        ext_tokens = set()
        for t in visible["from_token"]:
            if t not in local_set:
                ext_tokens.add(t)
        for t in visible["to_token"]:
            if t not in local_set:
                ext_tokens.add(t)
        stub_tokens = sorted(ext_tokens)

        tokens = local_tokens + stub_tokens
        index_of = {t: i for i, t in enumerate(tokens)}
        n_local = len(local_tokens)
        n = len(tokens)

        # Directed edges in local index space
        src = np.array([index_of[t] for t in visible["from_token"]], dtype=np.int64)
        dst = np.array([index_of[t] for t in visible["to_token"]], dtype=np.int64)

        # ---- node aggregates ------------------------------------------------
        in_deg = np.zeros(n)
        out_deg = np.zeros(n)
        total_in = np.zeros(n)
        total_out = np.zeros(n)
        cash_out_flag = np.zeros(n)
        np.add.at(in_deg, dst, 1.0)
        np.add.at(out_deg, src, 1.0)
        np.add.at(total_in, dst, visible["amount_paise"].to_numpy(dtype=float))
        np.add.at(total_out, src, visible["amount_paise"].to_numpy(dtype=float))
        co_src = src[visible["channel"].to_numpy() == "CASH_OUT"]
        cash_out_flag[co_src] = 1.0

        # Event stream per node for dwell + velocity
        events: dict[int, list[tuple[int, str]]] = {}
        in_ts = list(zip(dst, visible["ts_epoch"].to_numpy(dtype=np.int64)))
        out_ts = list(zip(src, visible["ts_epoch"].to_numpy(dtype=np.int64)))
        for node, ts_ in in_ts:
            events.setdefault(node, []).append((int(ts_), "in"))
        for node, ts_ in out_ts:
            events.setdefault(node, []).append((int(ts_), "out"))

        dwell_medians = np.zeros(n)
        velocity_1h = np.zeros(n)
        velocity_24h = np.zeros(n)
        for node, evs in events.items():
            evs.sort()
            dwells = []
            last_in = None
            for ts_, d in evs:
                if d == "in":
                    last_in = ts_
                elif last_in is not None:
                    dwells.append(float(ts_ - last_in))
                    last_in = None
            if dwells:
                dwell_medians[node] = float(np.median(dwells))
            ts_vals = np.array([e[0] for e in evs], dtype=np.int64)
            lo, peak = 0, 1
            for hi in range(len(ts_vals)):
                while ts_vals[hi] - ts_vals[lo] > 3600:
                    lo += 1
                peak = max(peak, hi - lo + 1)
            velocity_1h[node] = peak
            span_days = max(1.0, (ts_vals[-1] - ts_vals[0]) / 86_400.0)
            velocity_24h[node] = len(ts_vals) / span_days

        # New-payee / round / cross-bank ratios per sender
        first_seen = tx.groupby("to_token")["ts_epoch"].min().to_dict()
        sender_first = tx.groupby("from_token")["ts_epoch"].min().to_dict()
        new_payee_ratio = np.zeros(n)
        round_ratio = np.zeros(n)
        cross_bank_ratio = np.zeros(n)
        out_frame = visible
        for token, grp in out_frame.groupby("from_token"):
            i = index_of[token]
            s_first = sender_first.get(token, 0)
            payees = grp["to_token"].values
            new_flags = [(first_seen.get(p, 0) - s_first) <= 86_400 for p in payees]
            new_payee_ratio[i] = float(np.mean(new_flags)) if len(new_flags) else 0.0
            round_ratio[i] = float((grp["amount_paise"].to_numpy() % ROUND_UNIT_PAISE == 0).mean())
            cross_bank_ratio[i] = float(grp["from_bank"].ne(grp["to_bank"]).mean())

        node_features = np.stack(
            [
                np.clip(np.log1p(in_deg) / 5.0, 0, 1),
                np.clip(np.log1p(out_deg) / 5.0, 0, 1),
                _log_norm(total_in),
                _log_norm(total_out),
                np.clip(np.minimum(total_in, total_out) / np.maximum(total_in, 1.0), 0, 1),
                np.clip(dwell_medians / DWELL_NORM, 0, 1),
                np.clip(velocity_1h / VELOCITY_1H_NORM, 0, 1),
                np.clip(velocity_24h / VELOCITY_24H_NORM, 0, 1),
                new_payee_ratio,
                round_ratio,
                cross_bank_ratio,
                cash_out_flag,
            ],
            axis=1,
        ).astype(np.float32)

        # ---- edge features --------------------------------------------------
        prev_in_cursor: dict[int, int] = {}
        inflow_by_node: dict[int, list[int]] = {}
        for node, ts_ in in_ts:
            inflow_by_node.setdefault(node, []).append(int(ts_))
        for lst in inflow_by_node.values():
            lst.sort()

        edge_feats = np.zeros((len(src), len(EDGE_FEATURE_NAMES)), dtype=np.float32)
        amounts = visible["amount_paise"].to_numpy()
        ts_all = visible["ts_epoch"].to_numpy(dtype=np.int64)
        banks_from = visible["from_bank"].to_numpy()
        banks_to = visible["to_bank"].to_numpy()
        channels = visible["channel"].to_numpy()
        to_tokens = visible["to_token"].to_numpy()
        from_tokens = visible["from_token"].to_numpy()

        for e in range(len(src)):
            s = int(src[e])
            inflows = inflow_by_node.get(s, [])
            cursor = prev_in_cursor.get(s, 0)
            j = bisect.bisect_right(inflows, int(ts_all[e]), lo=cursor) - 1
            prev_in_cursor[s] = max(cursor, j + 1)
            dt = float(ts_all[e] - inflows[j]) if j >= 0 else DWELL_NORM
            payee_first = first_seen.get(to_tokens[e], 0)
            s_first = sender_first.get(from_tokens[e], 0)
            edge_feats[e] = [
                float(np.clip(np.log10(1.0 + amounts[e]) / LOG_PSCALE, 0, 1)),
                float(np.clip(dt / DWELL_NORM, 0, 1)),
                1.0 if banks_from[e] != banks_to[e] else 0.0,
                CHANNEL_TO_CODE.get(channels[e], 0) / 4.0,
                1.0 if int(amounts[e]) % ROUND_UNIT_PAISE == 0 else 0.0,
                1.0 if (payee_first - s_first) <= 86_400 else 0.0,
            ]

        edge_index = torch.tensor(np.stack([src, dst]), dtype=torch.long)
        edge_attr = torch.tensor(edge_feats, dtype=torch.float32)

        # Labels: ground-truth mule accounts (stubs always 0)
        acc_index = bank_accounts.drop_duplicates("token").set_index("token")
        y = np.zeros(n, dtype=np.int64)
        train_mask = np.zeros(n, dtype=bool)
        for t in local_tokens:
            i = index_of[t]
            y[i] = int(acc_index.loc[t, "is_mule"])
            train_mask[i] = True

        # Prune isolated nodes (no incident edges) when requested
        if min_degree > 0 and edge_index.numel() > 0:
            used = np.unique(np.concatenate([src, dst]))
            keep = np.zeros(n, dtype=bool)
            keep[used] = True
            if keep.sum() >= 2:
                remap = -np.ones(n, dtype=np.int64)
                remap[keep] = np.arange(int(keep.sum()))
                node_features = node_features[keep]
                y = y[keep]
                train_mask = train_mask[keep]
                tokens = [t for t, k in zip(tokens, keep) if k]
                edge_index = torch.tensor(remap[edge_index.numpy()], dtype=torch.long)
                n = int(keep.sum())

        data = Data(
            x=torch.tensor(node_features, dtype=torch.float32),
            edge_index=edge_index,
            edge_attr=edge_attr,
            y=torch.tensor(y, dtype=torch.long),
            train_mask=torch.tensor(train_mask, dtype=torch.bool),
        )
        data.num_nodes = n
        graphs[bank_id] = BankGraph(
            bank_id=bank_id,
            data=data,
            token_list=local_tokens,
            stub_list=stub_tokens,
        )

    return graphs
