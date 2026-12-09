"""/api/sim/* — evaluator-only simulation endpoints (RBAC + token guarded)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.db import RingMemberRow, RingRow
from app.routes.common import ApiError, get_session, require_evaluator, require_write
from app.services.live_sim import inject_ring, run_poison_stress

router = APIRouter(tags=["sim"])


@router.post("/api/sim/inject-ring", response_model=C.InjectRingResponse, status_code=202)
def sim_inject_ring(
    body: C.InjectRingRequest,
    request: Request,
    session: Session = Depends(get_session),
    _role: str = Depends(require_evaluator),
) -> C.InjectRingResponse:
    require_write()
    ring_id, _row = inject_ring(
        session,
        topology=body.topology.value if hasattr(body.topology, "value") else str(body.topology),
        banks_spanned=body.banks_spanned,
        member_count=body.member_count,
        total_flow_paise=body.total_flow_paise,
        dwell_sec=body.dwell_sec,
        ring_risk_target=body.ring_risk_target,
    )
    return C.InjectRingResponse(
        accepted=True,
        ring_id=ring_id,
        message=f"Injected labelled {body.topology} ring with {body.member_count} members across {body.banks_spanned} banks.",
    )


@router.post("/api/sim/poison", response_model=C.PoisonResponse)
def sim_poison(
    body: C.PoisonRequest,
    request: Request,
    _role: str = Depends(require_evaluator),
) -> C.PoisonResponse:
    require_write()
    if not 0.0 <= body.intensity <= 1.0:
        raise ApiError(400, "validation_error", "intensity must be within [0, 1]")
    estimates = run_poison_stress(
        request.app.state.Session,
        attack=body.attack.value if hasattr(body.attack, "value") else str(body.attack),
        compromised_bank=body.compromised_bank,
        intensity=body.intensity,
    )
    return C.PoisonResponse(
        accepted=True,
        attack=body.attack,
        compromised_bank=body.compromised_bank,
        intensity=body.intensity,
        fedavg_auroc_estimate=estimates["fedavg_auroc_estimate"],
        trimmed_mean_auroc_estimate=estimates["trimmed_mean_auroc_estimate"],
        message=(
            f"{str(body.attack).replace('_', '-').title()} poisoning armed on Bank {body.compromised_bank} "
            f"at intensity {body.intensity}. Measured AUROC — FedAvg: {estimates['fedavg_auroc_estimate']:.2f}, "
            f"FedTrimmedAvg: {estimates['trimmed_mean_auroc_estimate']:.2f}."
        ),
    )


@router.get("/api/sim/ground-truth/{ring_id}", response_model=C.GroundTruthRing)
def sim_ground_truth(
    ring_id: str,
    request: Request,
    session: Session = Depends(get_session),
    _role: str = Depends(require_evaluator),
) -> C.GroundTruthRing:
    data_dir = request.app.state.data_dir
    gt_path = data_dir / "ground_truth.json"
    if not gt_path.exists():
        raise ApiError(404, "not_found", f"no ground truth recorded for ring: {ring_id}")
    records = json.loads(gt_path.read_text())

    def _to_model(rec: dict) -> C.GroundTruthRing:
        return C.GroundTruthRing(
            ring_id=ring_id,
            source=rec.get("source", "planted_synthetic"),
            topology=rec["topology"],
            member_tokens=rec["member_tokens"],
            banks_spanned=int(rec.get("banks_spanned") or len(rec.get("bank_ids", [])) or 1),
            total_flow_paise=rec["total_flow_paise"],
            first_ts=_epoch_to_iso(rec["first_ts_epoch"]),
            last_ts=_epoch_to_iso(rec["last_ts_epoch"]),
            dwell_range_sec=rec["dwell_range_sec"],
            forwarding_ratio_range=rec["forwarding_ratio_range"],
            label=rec.get("label", "mule_ring"),
        )

    # exact id match (hand-authored corpora key truth by ring id)
    for rec in records:
        if rec["ring_id"] == ring_id:
            return _to_model(rec)

    # discovered rings get fresh ids — resolve the planted truth by member
    # overlap using the same matching rule as ring_eval (|P∩T| / min >= 0.5)
    members = {
        m.token
        for m in session.execute(select(RingMemberRow).where(RingMemberRow.ring_id == ring_id)).scalars()
    }
    if members:
        best, best_score = None, 0.0
        for rec in records:
            truth = set(rec["member_tokens"])
            score = len(members & truth) / max(1, min(len(members), len(truth)))
            if score > best_score:
                best, best_score = rec, score
        if best is not None and best_score >= 0.5:
            return _to_model(best)
    raise ApiError(404, "not_found", f"no ground truth recorded for ring: {ring_id}")


def _epoch_to_iso(ts: int) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
