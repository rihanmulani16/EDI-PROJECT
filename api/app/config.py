"""FraudMesh API configuration (env-driven, 12-factor)."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings

# Repo root: api/app/config.py -> parents[2]. Paths are anchored here so the
# server behaves identically from any working directory (local or Docker).
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DB = _REPO_ROOT / "data" / "fraudmesh.db"
_DEFAULT_DATA = _REPO_ROOT / "data" / "processed"


class Settings(BaseSettings):
    # dual DB: sqlite locally, postgres in cloud (set DATABASE_URL)
    database_url: str = f"sqlite:///{_DEFAULT_DB}"
    data_dir: Path = _DEFAULT_DATA
    demo_read_only: bool = False
    evaluator_token: str = "fraudmesh-evaluator-token"
    sse_keepalive_sec: float = 10.0
    api_version: str = "1.0.0"
    contract_version: str = "1.0.0"

    class Config:
        env_prefix = ""
        case_sensitive = False
        env_file = ".env"
        extra = "ignore"


settings = Settings()
