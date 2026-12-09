"""GET /api/health"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.config import settings
from app.db import CaseRow, RingRow
from app.routes.common import get_session

router = APIRouter(tags=["system"])


@router.get("/api/health", response_model=C.HealthStatus)
def get_health(request: Request, session: Session = Depends(get_session)) -> C.HealthStatus:
    rings = session.execute(select(func.count()).select_from(RingRow)).scalar() or 0
    cases = session.execute(select(func.count()).select_from(CaseRow)).scalar() or 0
    return C.HealthStatus(
        status="ok",
        version=settings.api_version,
        contract_version="1.0.0",
        database="postgresql" if request.app.state.dialect == "postgresql" else "sqlite",
        rings_loaded=int(rings),
        cases_indexed=int(cases),
        demo_read_only=settings.demo_read_only,
        generated_at=datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
