"""Live simulation service: SSE broker, labelled ring injection, poisoning stress.

* :class:`EventBroker` — thread-safe fan-out queue powering ``/api/stream/rings``.
* :func:`inject_ring` — synthesises a labelled mule ring with the same
  deterministic generator family as the digital twin, persists it and
  broadcasts a ``ring_created`` stream event.
* :func:`run_poison_stress` — arms the requested attack on one compromised bank
  and measures FedAvg vs FedTrimmedAvg AUROC **live** on subsampled local
  graphs (real in-process Flower aggregation, not a mock).
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import NarrativeRow, ReasonRow, RingEdgeRow, RingMemberRow, RingRow, utcnow_iso
from app.services.serializers import row_to_ring


def _iso_now() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class EventBroker:
    """Thread-safe bounded fan-out broker for SSE clients."""

    def __init__(self, maxlen: int = 500):
        self._lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._seq = 0

    def publish(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            event = dict(event)
            event.setdefault("ts_iso", _iso_now())
            event["_seq"] = self._seq
            self._events.append(event)
        return event

    def events_since(self, seq: int) -> list[dict[str, Any]]:
        with self._lock:
            return [e for e in self._events if e["_seq"] > seq]


broker = EventBroker()


# ---------------------------------------------------------------------------
# labelled ring injection
# ---------------------------------------------------------------------------

TOPOLOGY_HOPS = {
    "chain": lambda n: [(i, i + 1) for i in range(n - 1)],
    "fan_out": lambda n: [(0, i) for i in range(1, n)],
    "gather_scatter": lambda n: [(i, n // 2) for i in range(n // 2)]
    + [(n // 2, i) for i in range(n // 2 + 1, n)],
    "cycle": lambda n: [(i, (i + 1) % n) for i in range(n)],
}


def inject_ring(
    session: Session,
    topology: str,
    banks_spanned: int,
    member_count: int,
    total_flow_paise: int,
    dwell_sec: int | None = None,
    ring_risk_target: int | None = None,
) -> tuple[str, RingRow]:
    """Create a labelled synthetic ring and broadcast it on the stream."""
    stamp = f"{time.time():.6f}-{topology}-{member_count}"
    ring_id = f"ring_{hashlib.sha256(stamp.encode()).hexdigest()[:12]}"
    banks = [chr(ord("A") + (i % max(2, banks_spanned))) for i in range(member_count)]
    tokens = [
        "acc_" + hashlib.sha256(f"{ring_id}:m:{i}".encode()).hexdigest()[:32]
        for i in range(member_count)
    ]
    base_ts = int(time.time())
    dwell = int(dwell_sec or 420)
    hops = TOPOLOGY_HOPS[topology](member_count)

    hop_amount = max(1, total_flow_paise // max(1, len(hops)))
    edges = []
    ts = base_ts
    for i, (u, v) in enumerate(hops):
        ts += dwell
        key = f"{ring_id}|{u}|{v}|{ts}"
        edges.append(
            {
                "edge_id": f"edg_{hashlib.sha256(key.encode()).hexdigest()[:12]}",
                "tx_id": f"tx_{hashlib.sha256(('tx|' + key).encode()).hexdigest()[:12]}",
                "token_u": tokens[u],
                "token_v": tokens[v],
                "bank_u": banks[u],
                "bank_v": banks[v],
                "amount_paise": hop_amount,
                "ts_epoch": ts,
                "ts_iso": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "channel": "P2P" if i < len(hops) - 1 else "CASH_OUT",
                "is_cross_bank": banks[u] != banks[v],
                "is_suspicious": True,
                "forwarding_ratio": 0.92,
                "dwell_sec": float(dwell),
            }
        )

    risk = int(ring_risk_target) if ring_risk_target is not None else 82
    risk_components = {
        "pass_through": min(1.0, risk / 100 + 0.05),
        "velocity": risk / 100,
        "cross_bank_spread": min(1.0, banks_spanned / 4),
        "amount_concentration": risk / 100 * 0.8,
        "device_correlation": 0.6,
        "topology_match": 0.85,
    }
    created = utcnow_iso()
    row = RingRow(
        ring_id=ring_id,
        rank=1,
        ring_risk=risk,
        risk_band="critical" if risk >= 80 else "high" if risk >= 60 else "medium",
        risk_components=risk_components,
        banks_spanned=banks_spanned,
        bank_ids=sorted(set(banks)),
        member_count=member_count,
        edge_count=len(edges),
        total_flow_paise=hop_amount * len(edges),
        first_ts=edges[0]["ts_iso"],
        last_ts=edges[-1]["ts_iso"],
        duration_sec=dwell * len(edges),
        status="open",
        summary=(
            f"Live-injected {topology.replace('_', '-')} ring: {member_count} accounts across "
            f"{banks_spanned} banks moved Rs.{(hop_amount * len(edges)) / 100 / 100_000:.2f}L."
        ),
        recommended_action="freeze_account" if risk >= 80 else "escalate_to_team",
        is_cross_institution=banks_spanned >= 2,
        topology=topology if topology != "fan_out" else "fan_out",
        created_at=created,
        updated_at=created,
    )
    session.add(row)
    for i, token in enumerate(tokens):
        session.add(
            RingMemberRow(
                ring_id=ring_id,
                token=token,
                bank_id=banks[i],
                role="entry" if i == 0 else "cash_out" if i == member_count - 1 else "relay",
                local_risk=risk / 100,
                global_score=risk / 100,
                total_in_paise=hop_amount,
                total_out_paise=hop_amount,
                median_dwell_sec=float(dwell),
                first_ts=row.first_ts,
                last_ts=row.last_ts,
                in_degree=sum(1 for e in edges if e["token_v"] == token),
                out_degree=sum(1 for e in edges if e["token_u"] == token),
                hashed_device_id="dev_" + hashlib.sha256(f"{ring_id}:dev".encode()).hexdigest()[:16],
            )
        )
    for e in edges:
        session.add(RingEdgeRow(**e, ring_id=ring_id))
    session.add(
        ReasonRow(
            reason_id=f"rsn_rapid_pass_through_{ring_id[-4:]}",
            ring_id=ring_id,
            reason_type="RAPID_PASS_THROUGH",
            weight=0.9,
            headline="Live-injected ring: funds forwarded nearly intact within minutes",
            evidence=[
                {
                    "evidence_id": f"evd_dwell_{ring_id[-6:]}",
                    "metric": "median_dwell_sec",
                    "value": float(dwell),
                    "unit": "sec",
                    "subject_token": tokens[0],
                    "bank_id": banks[0],
                    "source": "ring_discovery",
                }
            ],
        )
    )
    session.add(
        NarrativeRow(
            ring_id=ring_id,
            payload={
                "provider": "template",
                "validated": True,
                "fallback_used": True,
                "sentences": [
                    {
                        "sentence": f"A median dwell time of {dwell // 60} minutes between hops shows rapid pass-through behaviour.",
                        "cites": [f"evd_dwell_{ring_id[-6:]}"],
                    }
                ],
                "attribution_label": "FraudMesh template narrator (offline)",
            },
        )
    )
    session.commit()

    event = broker.publish(
        {
            "type": "ring_created",
            "ring_id": ring_id,
            "ring": row_to_ring(row).model_dump(mode="json"),
            "message": f"Injected labelled {topology} ring {ring_id} (risk {risk}).",
        }
    )
    return ring_id, row


# ---------------------------------------------------------------------------
# poisoning stress
# ---------------------------------------------------------------------------

_graph_cache: dict[str, Any] = {}
_graph_lock = threading.Lock()


def _load_graphs(session_factory, max_nodes: int = 700):
    """Build (once) subsampled per-bank graphs from the seeded corpus."""
    import pandas as pd

    from app.db import RingMemberRow, TransactionRow
    from ml.data_prep.graph_builder import BankGraph, build_bank_graphs
    from ml.federation.runner import subsample_data

    with _graph_lock:
        if "graphs" in _graph_cache:
            return _graph_cache["graphs"]
        with session_factory() as s:
            rows = s.execute(TransactionRow.__table__.select()).mappings().all()
            member_rows = s.execute(RingMemberRow.__table__.select()).mappings().all()

        tx = pd.DataFrame(rows)
        if tx.empty:
            raise RuntimeError("no transactions loaded")
        tx = tx.rename(columns={"token_u": "from_token", "token_v": "to_token", "bank_u": "from_bank", "bank_v": "to_bank"})
        members = pd.DataFrame(member_rows)
        accounts = (
            pd.concat(
                [
                    tx[["from_token", "from_bank"]].rename(columns={"from_token": "token", "from_bank": "bank_id"}),
                    tx[["to_token", "to_bank"]].rename(columns={"to_token": "token", "to_bank": "bank_id"}),
                ]
            )
            .drop_duplicates("token")
        )
        mule = set(members["token"]) if len(members) else set()
        accounts["is_mule"] = accounts["token"].isin(mule).astype(int)
        accounts["hashed_device_id"] = None
        accounts["first_ts_epoch"] = int(tx["ts_epoch"].min())
        accounts["ground_truth_ring_id"] = None
        tx["is_laundering"] = 0
        tx["ground_truth_ring_id"] = None
        tx["hashed_device_id"] = None
        graphs = build_bank_graphs(accounts, tx)
        out: dict[str, BankGraph] = {}
        for b, g in graphs.items():
            sub = subsample_data(g.data, max_nodes, seed=0)
            n_local = int(sub.train_mask.sum()) if sub.train_mask is not None else sub.num_nodes
            out[b] = BankGraph(bank_id=b, data=sub, token_list=g.token_list[:n_local])
        _graph_cache["graphs"] = out
        return out


def run_poison_stress(
    session_factory,
    attack: str,
    compromised_bank: str,
    intensity: float,
    rounds: int = 3,
) -> dict[str, Any]:
    """Measure FedAvg vs FedTrimmedAvg under a live poisoning attack."""
    import numpy as np

    from ml.federation.client import BankNumPyClient, set_model_weights
    from ml.federation.poisoning import PoisonConfig
    from ml.federation.server import run_inprocess_federation
    from ml.federation.training import TrainConfig, evaluate_local
    from ml.models.dp_engine import TwoTierDPConfig
    from ml.models.gnn import FraudGNN

    graphs = _load_graphs(session_factory)

    def run(aggregation: str) -> float:
        clients = []
        for i, (bank, bg) in enumerate(sorted(graphs.items())):
            poison = None
            if bank == compromised_bank and intensity > 0:
                poison = PoisonConfig(attack=attack, compromised_bank=compromised_bank, intensity=intensity)
            clients.append(
                BankNumPyClient(
                    bg,
                    train_config=TrainConfig(local_epochs=1, family="private_graphsage", seed=i),
                    dp_config=TwoTierDPConfig(enabled=False, epsilon="inf"),
                    poison=poison,
                    seed=i,
                )
            )
        res = run_inprocess_federation(clients, aggregation, rounds)
        gm = FraudGNN()
        set_model_weights(gm, res.final_weights)
        aucs = []
        for c in clients:
            c.model.load_state_dict(gm.state_dict())
            aucs.append(evaluate_local(c.model, c.bank_graph.data)["auroc"])
        return float(np.mean(aucs))

    fedavg_auroc = run("fedavg")
    trimmed_auroc = run("fed_trimmed_avg")
    return {
        "fedavg_auroc_estimate": round(fedavg_auroc, 4),
        "trimmed_mean_auroc_estimate": round(trimmed_auroc, 4),
    }
