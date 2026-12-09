"""FraudMesh API configuration (env-driven, 12-factor)."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # dual DB: sqlite:///./data/fraudmesh.db (WAL) locally, postgres in cloud
    database_url: str = "sqlite:///./data/fraudmesh.db"
    data_dir: Path = Path("data/processed")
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
