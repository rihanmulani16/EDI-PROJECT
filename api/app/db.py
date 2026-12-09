"""SQLAlchemy 2.0 models + dual-database engine (SQLite WAL / PostgreSQL).

The ``decisions`` table is strictly append-only: database-level triggers reject
UPDATE and DELETE (SQLite ``RAISE(ABORT)`` / PostgreSQL ``RAISE EXCEPTION``).
New decisions supersede earlier ones via ``supersedes_decision_id``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def utcnow_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(DeclarativeBase):
    pass


class RingRow(Base):
    __tablename__ = "rings"
    ring_id = Column(String(40), primary_key=True)
    rank = Column(Integer, nullable=False)
    ring_risk = Column(Integer, nullable=False)
    risk_band = Column(String(16), nullable=False)
    risk_components = Column(JSON, nullable=False)
    banks_spanned = Column(Integer, nullable=False)
    bank_ids = Column(JSON, nullable=False)
    member_count = Column(Integer, nullable=False)
    edge_count = Column(Integer, nullable=False)
    total_flow_paise = Column(Integer, nullable=False)
    first_ts = Column(String(32), nullable=False)
    last_ts = Column(String(32), nullable=False)
    duration_sec = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, default="open")
    summary = Column(Text, nullable=False)
    recommended_action = Column(String(24), nullable=False)
    is_cross_institution = Column(Boolean, nullable=False)
    topology = Column(String(24), nullable=False)
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)
    seed_time = Column(String(32), nullable=True)


class RingMemberRow(Base):
    __tablename__ = "ring_members"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ring_id = Column(String(40), nullable=False, index=True)
    token = Column(String(40), nullable=False, index=True)
    bank_id = Column(String(2), nullable=False)
    role = Column(String(16), nullable=False)
    local_risk = Column(Float, nullable=False)
    global_score = Column(Float, nullable=False)
    total_in_paise = Column(Integer, nullable=False)
    total_out_paise = Column(Integer, nullable=False)
    median_dwell_sec = Column(Float, nullable=False)
    first_ts = Column(String(32), nullable=False)
    last_ts = Column(String(32), nullable=False)
    in_degree = Column(Integer, nullable=False)
    out_degree = Column(Integer, nullable=False)
    hashed_device_id = Column(String(24), nullable=True)
    new_payee_ratio = Column(Float, nullable=False, default=0.0)
    round_amount_ratio = Column(Float, nullable=False, default=0.0)
    dormant_days = Column(Float, nullable=False, default=0.0)


class RingEdgeRow(Base):
    __tablename__ = "ring_edges"
    edge_id = Column(String(40), primary_key=True)
    ring_id = Column(String(40), nullable=False, index=True)
    tx_id = Column(String(40), nullable=False)
    token_u = Column(String(40), nullable=False)
    token_v = Column(String(40), nullable=False)
    bank_u = Column(String(2), nullable=False)
    bank_v = Column(String(2), nullable=False)
    amount_paise = Column(Integer, nullable=False)
    ts_epoch = Column(Integer, nullable=False)
    ts_iso = Column(String(32), nullable=False)
    channel = Column(String(16), nullable=False)
    is_cross_bank = Column(Boolean, nullable=False)
    is_suspicious = Column(Boolean, nullable=False, default=True)
    forwarding_ratio = Column(Float, nullable=True)
    dwell_sec = Column(Float, nullable=True)


class TransactionRow(Base):
    __tablename__ = "transactions"
    tx_id = Column(String(40), primary_key=True)
    token_u = Column(String(40), nullable=False, index=True)
    token_v = Column(String(40), nullable=False, index=True)
    bank_u = Column(String(2), nullable=False)
    bank_v = Column(String(2), nullable=False)
    amount_paise = Column(Integer, nullable=False)
    amount_bucket = Column(String(16), nullable=False)
    ts_epoch = Column(Integer, nullable=False)
    ts_iso = Column(String(32), nullable=False)
    channel = Column(String(16), nullable=False)
    is_cross_bank = Column(Boolean, nullable=False)
    ring_id = Column(String(40), nullable=True, index=True)


class ReasonRow(Base):
    __tablename__ = "reasons"
    reason_id = Column(String(48), primary_key=True)
    ring_id = Column(String(40), nullable=False, index=True)
    reason_type = Column(String(32), nullable=False)
    weight = Column(Float, nullable=False)
    headline = Column(Text, nullable=False)
    evidence = Column(JSON, nullable=False)


class NarrativeRow(Base):
    __tablename__ = "narratives"
    ring_id = Column(String(40), primary_key=True)
    payload = Column(JSON, nullable=False)


class DecisionRow(Base):
    __tablename__ = "decisions"
    decision_id = Column(String(40), primary_key=True)
    ring_id = Column(String(40), nullable=False, index=True)
    action = Column(String(24), nullable=False)
    reason = Column(Text, nullable=False)
    actor_id = Column(String(64), nullable=False)
    actor_role = Column(String(16), nullable=False)
    model_recommendation = Column(String(24), nullable=False)
    supersedes_decision_id = Column(String(40), nullable=True)
    created_at = Column(String(32), nullable=False)
    immutable = Column(Boolean, nullable=False, default=True)


class CaseRow(Base):
    __tablename__ = "cases"
    case_id = Column(String(40), primary_key=True)
    ring_id = Column(String(40), nullable=False, index=True)
    label = Column(String(24), nullable=False, index=True)
    outcome_action = Column(String(24), nullable=False)
    decided_by = Column(String(64), nullable=False)
    decided_at = Column(String(32), nullable=False)
    reason_text = Column(Text, nullable=False)
    ring_risk = Column(Integer, nullable=False)
    banks_spanned = Column(Integer, nullable=False)
    member_count = Column(Integer, nullable=False)
    total_flow_paise = Column(Integer, nullable=False)
    topology = Column(String(24), nullable=False)
    shape_summary = Column(Text, nullable=False)
    top_reason_types = Column(JSON, nullable=False)
    created_at = Column(String(32), nullable=False)
    shape_nodes = Column(JSON, nullable=False, default=list)
    shape_edges = Column(JSON, nullable=False, default=list)


_SQLITE_TRIGGERS = [
    "CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions "
    "BEGIN SELECT RAISE(ABORT, 'decisions table is append-only: UPDATE rejected'); END;",
    "CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions "
    "BEGIN SELECT RAISE(ABORT, 'decisions table is append-only: DELETE rejected'); END;",
]

_PG_TRIGGERS = [
    "CREATE OR REPLACE FUNCTION fraudmesh_decisions_append_only() RETURNS trigger AS $$ "
    "BEGIN RAISE EXCEPTION 'decisions table is append-only: % rejected', TG_OP; END; $$ LANGUAGE plpgsql;",
    "DROP TRIGGER IF EXISTS decisions_no_update ON decisions;",
    "CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions "
    "FOR EACH ROW EXECUTE FUNCTION fraudmesh_decisions_append_only();",
    "DROP TRIGGER IF EXISTS decisions_no_delete ON decisions;",
    "CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions "
    "FOR EACH ROW EXECUTE FUNCTION fraudmesh_decisions_append_only();",
]


def make_engine(database_url: str):
    if database_url.startswith("sqlite"):
        path = database_url.split("///", 1)[-1]
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(database_url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()
    else:
        engine = create_engine(database_url, pool_pre_ping=True)
    return engine


def init_db(engine) -> None:
    Base.metadata.create_all(engine)
    ddl = _SQLITE_TRIGGERS if engine.dialect.name == "sqlite" else _PG_TRIGGERS
    with engine.begin() as conn:
        for stmt in ddl:
            conn.execute(text(stmt))


def make_session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
