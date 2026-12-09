"""Load the pipeline export (data/processed) into the API database.

If the export is missing (fresh clone), a deterministic minimal corpus is
generated in-process so the API always boots offline with zero credentials.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import (
    CaseRow,
    DecisionRow,
    NarrativeRow,
    ReasonRow,
    RingEdgeRow,
    RingMemberRow,
    RingRow,
    TransactionRow,
    utcnow_iso,
)
from app.services.serializers import amount_bucket


def _read_parquet(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


def seed_database(session: Session, data_dir: Path) -> dict:
    """Idempotent seed: skip when rings already exist."""
    existing = session.execute(select(RingRow.ring_id).limit(1)).first()
    if existing:
        return {"seeded": False, "reason": "already populated"}

    rings = _read_parquet(data_dir / "rings.parquet")
    if rings.empty:
        from ml.export_parquet import run_pipeline

        run_pipeline(out_dir=data_dir, quick=True)
        rings = _read_parquet(data_dir / "rings.parquet")

    members = _read_parquet(data_dir / "members.parquet")
    edges = _read_parquet(data_dir / "edges.parquet")
    transactions = _read_parquet(data_dir / "transactions.parquet")
    reasons = _read_parquet(data_dir / "reasons.parquet")
    cases = _read_parquet(data_dir / "cases.parquet")

    narratives_path = data_dir / "narrative.json"
    narratives = json.loads(narratives_path.read_text()) if narratives_path.exists() else []

    for r in rings.to_dict("records"):
        session.add(
            RingRow(
                ring_id=r["ring_id"],
                rank=int(r["rank"]),
                ring_risk=int(r["ring_risk"]),
                risk_band=r["risk_band"],
                risk_components={
                    "pass_through": float(r["pass_through"]),
                    "velocity": float(r["velocity"]),
                    "cross_bank_spread": float(r["cross_bank_spread"]),
                    "amount_concentration": float(r["amount_concentration"]),
                    "device_correlation": float(r["device_correlation"]),
                    "topology_match": float(r["topology_match"]),
                },
                banks_spanned=int(r["banks_spanned"]),
                bank_ids=str(r["bank_ids"]).split(",") if isinstance(r["bank_ids"], str) else list(r["bank_ids"]),
                member_count=int(r["member_count"]),
                edge_count=int(r["edge_count"]),
                total_flow_paise=int(r["total_flow_paise"]),
                first_ts=r["first_ts"],
                last_ts=r["last_ts"],
                duration_sec=int(r["duration_sec"]),
                status=r["status"],
                summary=r["summary"],
                recommended_action=r["recommended_action"],
                is_cross_institution=bool(r["is_cross_institution"]),
                topology=r["topology"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                seed_time=r.get("seed_time"),
            )
        )

    for m in members.to_dict("records"):
        session.add(
            RingMemberRow(
                ring_id=m["ring_id"],
                token=m["token"],
                bank_id=m["bank_id"],
                role=m["role"],
                local_risk=float(m["local_risk"]),
                global_score=float(m["global_score"]),
                total_in_paise=int(m["total_in_paise"]),
                total_out_paise=int(m["total_out_paise"]),
                median_dwell_sec=float(m["median_dwell_sec"]),
                first_ts=m["first_ts"],
                last_ts=m["last_ts"],
                in_degree=int(m["in_degree"]),
                out_degree=int(m["out_degree"]),
                hashed_device_id=None if pd.isna(m.get("hashed_device_id")) or m.get("hashed_device_id") is None else str(m["hashed_device_id"]),
                new_payee_ratio=float(m.get("new_payee_ratio") or 0.0),
                round_amount_ratio=float(m.get("round_amount_ratio") or 0.0),
                dormant_days=float(m.get("dormant_days") or 0.0),
            )
        )

    for e in edges.to_dict("records"):
        session.add(
            RingEdgeRow(
                edge_id=e["edge_id"] if isinstance(e["edge_id"], str) and e["edge_id"].startswith("edg_") else f"edg_{str(e['edge_id'])[-12:]}",
                ring_id=e["ring_id"],
                tx_id=e["tx_id"] if str(e["tx_id"]).startswith("tx_") else f"tx_{str(e['tx_id'])[-12:]}",
                token_u=e["token_u"],
                token_v=e["token_v"],
                bank_u=e["bank_u"],
                bank_v=e["bank_v"],
                amount_paise=int(e["amount_paise"]),
                ts_epoch=int(e["ts_epoch"]),
                ts_iso=e.get("ts_iso") or utcnow_iso(),
                channel=e["channel"],
                is_cross_bank=bool(e["is_cross_bank"]),
                is_suspicious=bool(e.get("is_suspicious", True)),
                forwarding_ratio=None if e.get("forwarding_ratio") is None or (isinstance(e.get("forwarding_ratio"), float) and pd.isna(e.get("forwarding_ratio"))) else float(e["forwarding_ratio"]),
                dwell_sec=None if e.get("dwell_sec") is None or (isinstance(e.get("dwell_sec"), float) and pd.isna(e.get("dwell_sec"))) else float(e["dwell_sec"]),
            )
        )

    for t in transactions.to_dict("records"):
        tx_id = t["tx_id"] if str(t["tx_id"]).startswith("tx_") else f"tx_{str(t['tx_id'])[-12:]}"
        amount = int(t["amount_paise"])
        ts_iso = t.get("ts_iso")
        if not isinstance(ts_iso, str) or not ts_iso:
            from datetime import datetime, timezone

            ts_iso = datetime.fromtimestamp(int(t["ts_epoch"]), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ring_id = t.get("ground_truth_ring_id")
        if ring_id is not None and not isinstance(ring_id, str):
            ring_id = None
        session.add(
            TransactionRow(
                tx_id=tx_id,
                token_u=t["from_token"],
                token_v=t["to_token"],
                bank_u=t["from_bank"],
                bank_v=t["to_bank"],
                amount_paise=amount,
                amount_bucket=amount_bucket(amount),
                ts_epoch=int(t["ts_epoch"]),
                ts_iso=ts_iso,
                channel=t["channel"],
                is_cross_bank=bool(t["from_bank"] != t["to_bank"]),
                ring_id=None,  # ground-truth ring ids stay evaluator-only
            )
        )

    for r in reasons.to_dict("records"):
        evidence = r["evidence"]
        if isinstance(evidence, str):
            evidence = json.loads(evidence)
        elif not isinstance(evidence, list):
            evidence = list(evidence)
        session.add(
            ReasonRow(
                reason_id=r["reason_id"],
                ring_id=r["ring_id"],
                reason_type=r["reason_type"],
                weight=float(r["weight"]),
                headline=r["headline"],
                evidence=evidence,
            )
        )

    for n in narratives:
        session.add(NarrativeRow(ring_id=n["ring_id"], payload={k: v for k, v in n.items() if k != "ring_id"}))

    for c in cases.to_dict("records"):
        session.add(
            CaseRow(
                case_id=c["case_id"],
                ring_id=c["ring_id"],
                label=c["label"],
                outcome_action=c["outcome_action"],
                decided_by=c["decided_by"],
                decided_at=c["decided_at"],
                reason_text=c["reason_text"],
                ring_risk=int(c["ring_risk"]),
                banks_spanned=int(c["banks_spanned"]),
                member_count=int(c["member_count"]),
                total_flow_paise=int(c["total_flow_paise"]),
                topology=c["topology"],
                shape_summary=c["shape_summary"],
                top_reason_types=list(c["top_reason_types"]),
                created_at=c["created_at"],
                shape_nodes=[],
                shape_edges=[],
            )
        )

    session.commit()
    return {
        "seeded": True,
        "rings": int(len(rings)),
        "members": int(len(members)),
        "edges": int(len(edges)),
        "transactions": int(len(transactions)),
        "reasons": int(len(reasons)),
        "cases": int(len(cases)),
    }
