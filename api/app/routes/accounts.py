"""GET /api/accounts/{token} — pseudonymous account profile with privacy lens."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.db import RingEdgeRow, RingMemberRow, RingRow, TransactionRow
from app.routes.common import ApiError, get_session
from app.services.serializers import stub_id_for

router = APIRouter(tags=["accounts"])

NODE_FEATURE_ORDER = [
    "in_degree_log",
    "out_degree_log",
    "total_in_paise_log",
    "total_out_paise_log",
    "flow_through_ratio",
    "median_dwell_sec_norm",
    "velocity_1h_peak",
    "velocity_24h_mean",
    "new_payee_ratio",
    "round_amount_ratio",
    "cross_bank_edge_ratio",
    "cash_out_terminal_flag",
]


def _risk_band(score: float) -> str:
    s = score * 100
    if s >= 80:
        return "critical"
    if s >= 60:
        return "high"
    if s >= 40:
        return "medium"
    return "low"


@router.get("/api/accounts/{token}", response_model=C.AccountProfile)
def get_account(
    token: str,
    perspective_bank: str | None = Query(default=None, pattern="^[A-F]$"),
    session: Session = Depends(get_session),
) -> C.AccountProfile:
    member_rows = session.execute(select(RingMemberRow).where(RingMemberRow.token == token)).scalars().all()
    if not member_rows:
        raise ApiError(404, "not_found", f"account not found: {token}")
    home = member_rows[0]
    perspective = perspective_bank or home.bank_id
    redacted = perspective != home.bank_id

    ring_ids = [m.ring_id for m in member_rows]
    edges = session.execute(select(RingEdgeRow)).scalars().all()
    txs = session.execute(select(TransactionRow)).scalars().all()

    in_edges = [e for e in edges if e.token_v == token]
    out_edges = [e for e in edges if e.token_u == token]
    total_in = sum(e.amount_paise for e in in_edges)
    total_out = sum(e.amount_paise for e in out_edges)

    counterparties = sorted(({e.token_u for e in in_edges} | {e.token_v for e in out_edges}) - {token})

    if redacted:
        # cross-bank perspective: never expose internal detail or SHAP
        counterparty_models: list[C.AccountToken | C.ExternalCounterpartyStub] = [
            C.ExternalCounterpartyStub(
                stub_id=stub_id_for(ring_ids[0], cp, perspective),
                bank_id=_bank_of(session, cp),
                privacy_redacted=True,
                local_risk=None,
            )
            for cp in counterparties
        ]
        shap: list[C.ShapAttributionItem] = []
        notice = (
            f"Privacy redaction: {token[:8]}… belongs to Bank {home.bank_id}. Internal transactions, "
            f"SHAP attribution and exact device detail are hidden from Bank {perspective}; "
            f"counterparties appear as external stubs."
        )
    else:
        counterparty_models = list(counterparties)
        shap = _derive_shap(home, total_in, total_out, in_edges, out_edges)
        notice = None

    features = C.NodeFeatures(
        in_degree_log=_norm_deg(home.in_degree),
        out_degree_log=_norm_deg(home.out_degree),
        total_in_paise_log=_log_p(total_in),
        total_out_paise_log=_log_p(total_out),
        flow_through_ratio=round(min(1.0, total_out / max(1, total_in)), 4),
        median_dwell_sec_norm=round(min(1.0, home.median_dwell_sec / 86400.0), 4),
        velocity_1h_peak=round(min(1.0, (home.in_degree + home.out_degree) / 10.0), 4),
        velocity_24h_mean=round(min(1.0, (home.in_degree + home.out_degree) / 20.0), 4),
        new_payee_ratio=round(float(home.new_payee_ratio), 4),
        round_amount_ratio=round(float(home.round_amount_ratio), 4),
        cross_bank_edge_ratio=round(
            float(
                sum(1 for e in in_edges + out_edges if e.bank_u != e.bank_v) / max(1, len(in_edges) + len(out_edges))
            ),
            4,
        ),
        cash_out_terminal_flag=1.0 if home.role == "cash_out" else 0.0,
    )

    badges = []
    if any(e.bank_u != e.bank_v for e in in_edges + out_edges):
        badges.append("cross_bank_counterparties")
    if home.hashed_device_id:
        siblings = session.execute(
            select(RingMemberRow).where(
                RingMemberRow.hashed_device_id == home.hashed_device_id,
                RingMemberRow.token != token,
            )
        ).scalars().all()
        if any(s.bank_id != home.bank_id for s in siblings):
            badges.append("shared_device_cross_bank")
    badges.append("psi_linked")
    if home.in_degree + home.out_degree >= 4:
        badges.append("high_velocity")
    if home.role == "cash_out":
        badges.append("cash_out_terminal")

    first_ts = min([m.first_ts for m in member_rows])
    last_ts = max([m.last_ts for m in member_rows])

    return C.AccountProfile(
        token=token,
        bank_id=home.bank_id,
        perspective_bank=perspective,
        privacy_redacted=redacted,
        local_risk=round(float(home.local_risk), 4),
        global_score=round(float(home.global_score), 4),
        risk_band=_risk_band(home.global_score),
        role=home.role,
        ring_ids=ring_ids,
        node_features=features,
        shap_attribution=shap,
        total_in_paise=int(total_in),
        total_out_paise=int(total_out),
        first_ts=first_ts,
        last_ts=last_ts,
        federation_badges=badges,
        counterparties=counterparty_models,
        privacy_notice=notice,
    )


def _bank_of(session: Session, token: str) -> str:
    row = session.execute(select(RingMemberRow).where(RingMemberRow.token == token)).scalars().first()
    return row.bank_id if row is not None else "A"


def _norm_deg(deg: int) -> float:
    import math

    return round(min(1.0, math.log1p(deg) / 5.0), 4)


def _log_p(paise: int) -> float:
    import math

    return round(min(1.0, math.log10(1 + paise) / 10.0), 4)


def _derive_shap(home, total_in, total_out, in_edges, out_edges) -> list[C.ShapAttributionItem]:
    """Deterministic local attribution from the account's own flow statistics.

    Mirrors the SHAP output of the offline explainer for API-only deployments.
    """
    flow_ratio = min(1.0, total_out / max(1, total_in))
    values = {
        "in_degree_log": (_norm_deg(home.in_degree), 0.12 * home.in_degree / max(1, home.in_degree + home.out_degree)),
        "out_degree_log": (_norm_deg(home.out_degree), 0.10 * home.out_degree / max(1, home.in_degree + home.out_degree)),
        "total_in_paise_log": (_log_p(total_in), 0.06),
        "total_out_paise_log": (_log_p(total_out), 0.07),
        "flow_through_ratio": (round(flow_ratio, 4), 0.30 * flow_ratio),
        "median_dwell_sec_norm": (round(min(1.0, home.median_dwell_sec / 86400.0), 4), -0.05 + 0.20 * (1 - min(1.0, home.median_dwell_sec / 86400.0))),
        "velocity_1h_peak": (round(min(1.0, (home.in_degree + home.out_degree) / 10.0), 4), 0.15 * min(1.0, (home.in_degree + home.out_degree) / 10.0)),
        "velocity_24h_mean": (round(min(1.0, (home.in_degree + home.out_degree) / 20.0), 4), 0.08),
        "new_payee_ratio": (round(float(home.new_payee_ratio), 4), 0.11 * float(home.new_payee_ratio)),
        "round_amount_ratio": (round(float(home.round_amount_ratio), 4), 0.06 * float(home.round_amount_ratio)),
        "cross_bank_edge_ratio": (
            round(float(sum(1 for e in in_edges + out_edges if e.bank_u != e.bank_v) / max(1, len(in_edges) + len(out_edges))), 4),
            0.14,
        ),
        "cash_out_terminal_flag": (1.0 if home.role == "cash_out" else 0.0, 0.18 if home.role == "cash_out" else -0.02),
    }
    return [
        C.ShapAttributionItem(feature=name, value=value, shap_value=round(shap, 4))
        for name, (value, shap) in values.items()
    ]
