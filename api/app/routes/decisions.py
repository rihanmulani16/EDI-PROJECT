"""POST /api/rings/{ring_id}/decision (append-only) + GET /api/decisions."""

from __future__ import annotations

import hashlib
import time

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.config import settings
from app.db import DecisionRow, RingMemberRow, RingRow, utcnow_iso
from app.routes.common import (
    ApiError,
    actor_id_from_header,
    get_role,
    get_session,
    require_write,
)
from app.services import rag_service
from app.services.data_loader import *  # noqa: F401,F403 (keeps loader import surface stable)
from app.services.live_sim import broker
from app.services.serializers import row_to_decision
from ml.explainability.rag import ClosedCase

router = APIRouter(tags=["decisions"])

ACTION_TO_STATUS = {
    "freeze_account": "confirmed_mule",
    "escalate_to_team": "escalated_pending",
    "dismiss_alert": "false_positive",
}


@router.post("/api/rings/{ring_id}/decision", response_model=C.Decision, status_code=201)
def create_decision(
    ring_id: str,
    body: C.DecisionCreate,
    session: Session = Depends(get_session),
    role: str = Depends(get_role),
    actor: str = Depends(actor_id_from_header),
) -> C.Decision:
    require_write()
    ring = session.get(RingRow, ring_id)
    if ring is None:
        raise ApiError(404, "not_found", f"ring not found: {ring_id}")
    if len(body.reason) < 10:
        raise ApiError(400, "validation_error", "reason must be at least 10 characters")

    stamp = f"{ring_id}|{actor}|{body.action}|{time.time():.6f}"
    decision_id = f"dec_{hashlib.sha256(stamp.encode()).hexdigest()[:12]}"
    current = session.execute(
        select(DecisionRow).where(DecisionRow.ring_id == ring_id).order_by(DecisionRow.created_at)
    ).scalars().all()
    supersedes = current[-1].decision_id if current else None

    model_recommendation = body.model_recommendation or ring.recommended_action
    row = DecisionRow(
        decision_id=decision_id,
        ring_id=ring_id,
        action=body.action.value if hasattr(body.action, "value") else str(body.action),
        reason=body.reason,
        actor_id=actor,
        actor_role=role,
        model_recommendation=model_recommendation.value if hasattr(model_recommendation, "value") else str(model_recommendation),
        supersedes_decision_id=supersedes,
        created_at=utcnow_iso(),
        immutable=True,
    )
    session.add(row)
    ring.status = ACTION_TO_STATUS[row.action]
    ring.updated_at = utcnow_iso()
    session.commit()

    # live RAG index update from the analyst's decision
    members = session.execute(select(RingMemberRow).where(RingMemberRow.ring_id == ring_id)).scalars().all()
    rag_service.add_decision_case(
        ClosedCase(
            case_id=f"case_{hashlib.sha256(('case|' + decision_id).encode()).hexdigest()[:12]}",
            ring_id=ring_id,
            label=ACTION_TO_STATUS[row.action],
            outcome_action=row.action,
            decided_by=actor,
            decided_at=row.created_at,
            reason_text=row.reason,
            ring_risk=ring.ring_risk,
            banks_spanned=ring.banks_spanned,
            member_count=ring.member_count,
            total_flow_paise=ring.total_flow_paise,
            topology=ring.topology,
            shape_summary=ring.summary,
            top_reason_types=[],
            created_at=row.created_at,
        )
    )

    broker.publish(
        {
            "type": "decision_recorded",
            "ring_id": ring_id,
            "ring": None,
            "message": f"Decision {row.action} recorded on {ring_id} by {actor}.",
        }
    )
    return row_to_decision(row)


@router.get("/api/decisions", response_model=C.DecisionList)
def list_decisions(
    session: Session = Depends(get_session),
    ring_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> C.DecisionList:
    stmt = select(DecisionRow).order_by(DecisionRow.created_at.desc())
    if ring_id:
        stmt = stmt.where(DecisionRow.ring_id == ring_id)
    rows = session.execute(stmt).scalars().all()
    return C.DecisionList(decisions=[row_to_decision(r) for r in rows[:limit]], total=len(rows))
