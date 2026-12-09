"""GET /api/cases — searchable closed-case repository (false positives visible)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.db import CaseRow
from app.routes.common import get_session
from app.services.serializers import row_to_case

router = APIRouter(tags=["cases"])


@router.get("/api/cases", response_model=C.CaseList)
def list_cases(
    session: Session = Depends(get_session),
    label: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> C.CaseList:
    rows = session.execute(select(CaseRow)).scalars().all()
    if label:
        rows = [r for r in rows if r.label == label]
    if q:
        needle = q.lower()
        rows = [
            r
            for r in rows
            if needle in r.reason_text.lower() or needle in r.shape_summary.lower() or needle in r.topology
        ]
    counts = {"confirmed_mule": 0, "false_positive": 0, "escalated_pending": 0}
    all_rows = session.execute(select(CaseRow)).scalars().all()
    for r in all_rows:
        counts[r.label] = counts.get(r.label, 0) + 1

    total = len(rows)
    page = rows[offset : offset + limit]
    return C.CaseList(
        cases=[row_to_case(r) for r in page],
        total=total,
        limit=limit,
        offset=offset,
        label_counts=counts,
    )
