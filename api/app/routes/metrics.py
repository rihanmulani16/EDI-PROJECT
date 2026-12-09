"""GET /api/metrics — evaluation metrics from data/processed/metrics.json."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request

from app import schemas_generated as C
from app.routes.common import ApiError

router = APIRouter(tags=["system"])


@router.get("/api/metrics", response_model=C.EvaluationMetrics)
def get_metrics(request: Request) -> C.EvaluationMetrics:
    data_dir = request.app.state.data_dir
    path = data_dir / "metrics.json"
    if not path.exists():
        raise ApiError(404, "not_found", "metrics.json not found — run the ML pipeline export first")
    payload = json.loads(path.read_text())
    return C.EvaluationMetrics(**payload)
