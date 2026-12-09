"""FraudMesh FastAPI application factory (14 OpenAPI endpoints, SSE, RBAC)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.db import init_db, make_engine, make_session_factory
from app.routes import accounts, cases, decisions, health, metrics, rings, sim, stream
from app.routes.common import ApiError
from app.services.data_loader import seed_database


def create_app(database_url: str | None = None, data_dir: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="FraudMesh API",
        version=settings.api_version,
        description=(
            "Privacy-preserving federated graph learning for cross-bank mule account detection. "
            "All monetary amounts are integer paise; timestamps are ISO-8601 UTC. "
            "Human-in-the-loop only: predictions are recommendations; decisions require a "
            ">= 10 character reason in an immutable audit log."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
    )

    engine = make_engine(database_url or settings.database_url)
    init_db(engine)
    app.state.engine = engine
    app.state.Session = make_session_factory(engine)
    app.state.dialect = engine.dialect.name
    app.state.data_dir = Path(data_dir or settings.data_dir)

    with app.state.Session() as session:
        app.state.seed_info = seed_database(session, app.state.data_dir)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, exc: ApiError):
        body = {"error": {"code": exc.code, "message": exc.message}}
        if exc.details is not None:
            body["error"]["details"] = exc.details
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException):
        code = {404: "not_found", 403: "forbidden", 400: "validation_error"}.get(exc.status_code, "internal_error")
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": str(exc.detail)}},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": "request validation failed", "details": {"errors": exc.errors()}}},
        )

    from fastapi import Depends

    from app.routes.common import get_role

    for router in (
        health.router,
        rings.router,
        accounts.router,
        decisions.router,
        cases.router,
        metrics.router,
        stream.router,
        sim.router,
    ):
        # every endpoint validates the X-FraudMesh-Role header (defaults to analyst)
        app.include_router(router, dependencies=[Depends(get_role)])

    return app


def main() -> None:  # pragma: no cover - uvicorn entry point
    import uvicorn

    uvicorn.run("app.main:create_app", factory=True, host="0.0.0.0", port=8000)


if __name__ == "__main__":  # pragma: no cover
    main()
