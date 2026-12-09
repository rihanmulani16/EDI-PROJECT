"""Shared route dependencies: DB session, RBAC, structured errors."""

from __future__ import annotations

from typing import Any, Generator

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.config import settings


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


def get_session(request: Request) -> Generator[Session, None, None]:
    session: Session = request.app.state.Session()
    try:
        yield session
    finally:
        session.close()


def get_role(
    x_fraud_mesh_role: str | None = Header(default=None, alias="X-FraudMesh-Role"),
) -> str:
    role = (x_fraud_mesh_role or "analyst").strip().lower()
    if role not in ("analyst", "lead", "evaluator"):
        raise ApiError(403, "forbidden", f"unknown role: {role}")
    return role


def require_evaluator(
    role: str = Depends(get_role),
    x_evaluator_token: str | None = Header(default=None, alias="X-Evaluator-Token"),
) -> str:
    if role != "evaluator":
        raise ApiError(403, "forbidden", "evaluator role required for simulation endpoints")
    if not x_evaluator_token or x_evaluator_token != settings.evaluator_token:
        raise ApiError(403, "forbidden", "invalid or missing X-Evaluator-Token")
    return role


def require_write() -> None:
    if settings.demo_read_only:
        raise ApiError(
            403,
            "read_only_mode",
            "This deployment runs with DEMO_READ_ONLY=true. Write endpoints are disabled.",
        )


def actor_id_from_header(x_fraud_mesh_actor: str | None = Header(default=None, alias="X-FraudMesh-Actor")) -> str:
    return (x_fraud_mesh_actor or "anonymous").strip()[:64] or "anonymous"
