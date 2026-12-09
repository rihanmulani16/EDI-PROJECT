"""Row -> contract-model serializers. Every response is validated against the
generated Pydantic v2 models from ``contract/openapi.yaml``."""

from __future__ import annotations

import hashlib
from typing import Any

from app import schemas_generated as C


def amount_bucket(amount_paise: int) -> str:
    if amount_paise < 100_000:
        return "b0_lt_1k"
    if amount_paise < 1_000_000:
        return "b1_1k_10k"
    if amount_paise < 10_000_000:
        return "b2_10k_1l"
    if amount_paise < 100_000_000:
        return "b3_1l_10l"
    return "b4_gt_10l"


def stub_id_for(ring_id: str, token: str, perspective_bank: str) -> str:
    """Deterministic, non-reversible stub identity per (ring, external token, viewer)."""
    digest = hashlib.sha256(f"{ring_id}|{token}|{perspective_bank}".encode()).hexdigest()
    return f"ext_{digest[:12]}"


def risk_band_of(ring_risk: int) -> str:
    if ring_risk >= 80:
        return "critical"
    if ring_risk >= 60:
        return "high"
    if ring_risk >= 40:
        return "medium"
    return "low"


def row_to_ring(row) -> C.Ring:
    return C.Ring(
        ring_id=row.ring_id,
        rank=row.rank,
        ring_risk=row.ring_risk,
        risk_band=row.risk_band,
        risk_components=row.risk_components,
        banks_spanned=row.banks_spanned,
        bank_ids=row.bank_ids,
        member_count=row.member_count,
        edge_count=row.edge_count,
        total_flow_paise=row.total_flow_paise,
        first_ts=row.first_ts,
        last_ts=row.last_ts,
        duration_sec=row.duration_sec,
        status=row.status,
        summary=row.summary,
        recommended_action=row.recommended_action,
        is_cross_institution=row.is_cross_institution,
        topology=row.topology,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def row_to_member(row) -> C.RingMember:
    return C.RingMember(
        token=row.token,
        bank_id=row.bank_id,
        role=row.role,
        local_risk=row.local_risk,
        global_score=row.global_score,
        total_in_paise=row.total_in_paise,
        total_out_paise=row.total_out_paise,
        median_dwell_sec=row.median_dwell_sec,
        first_ts=row.first_ts,
        last_ts=row.last_ts,
        in_degree=row.in_degree,
        out_degree=row.out_degree,
        hashed_device_id=row.hashed_device_id,
    )


def row_to_edge(row) -> C.RingEdge:
    return C.RingEdge(
        edge_id=row.edge_id,
        tx_id=row.tx_id,
        token_u=row.token_u,
        token_v=row.token_v,
        bank_u=row.bank_u,
        bank_v=row.bank_v,
        amount_paise=row.amount_paise,
        ts_epoch=row.ts_epoch,
        ts_iso=row.ts_iso,
        channel=row.channel,
        is_cross_bank=row.is_cross_bank,
        is_suspicious=row.is_suspicious,
        forwarding_ratio=row.forwarding_ratio,
        dwell_sec=row.dwell_sec,
    )


def row_to_lens_edge(row, token_u: str, token_v: str) -> C.LensEdge:
    return C.LensEdge(
        edge_id=row.edge_id,
        tx_id=row.tx_id,
        token_u=token_u,
        token_v=token_v,
        bank_u=row.bank_u,
        bank_v=row.bank_v,
        amount_paise=row.amount_paise,
        ts_epoch=row.ts_epoch,
        ts_iso=row.ts_iso,
        channel=row.channel,
        is_cross_bank=row.is_cross_bank,
        is_suspicious=row.is_suspicious,
        forwarding_ratio=row.forwarding_ratio,
        dwell_sec=row.dwell_sec,
    )


def row_to_transaction(row) -> C.Transaction:
    return C.Transaction(
        tx_id=row.tx_id,
        token_u=row.token_u,
        token_v=row.token_v,
        bank_u=row.bank_u,
        bank_v=row.bank_v,
        amount_paise=row.amount_paise,
        amount_bucket=row.amount_bucket,
        ts_epoch=row.ts_epoch,
        ts_iso=row.ts_iso,
        channel=row.channel,
        is_cross_bank=row.is_cross_bank,
        ring_id=row.ring_id,
    )


def row_to_reason(row) -> C.Reason:
    return C.Reason(
        reason_id=row.reason_id,
        reason_type=row.reason_type,
        weight=row.weight,
        headline=row.headline,
        evidence=row.evidence,
    )


def row_to_decision(row) -> C.Decision:
    return C.Decision(
        decision_id=row.decision_id,
        ring_id=row.ring_id,
        action=row.action,
        reason=row.reason,
        actor_id=row.actor_id,
        actor_role=row.actor_role,
        model_recommendation=row.model_recommendation,
        supersedes_decision_id=row.supersedes_decision_id,
        created_at=row.created_at,
        immutable=True,
    )


def row_to_case(row) -> C.ClosedCase:
    return C.ClosedCase(
        case_id=row.case_id,
        ring_id=row.ring_id,
        label=row.label,
        outcome_action=row.outcome_action,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
        reason_text=row.reason_text,
        ring_risk=row.ring_risk,
        banks_spanned=row.banks_spanned,
        member_count=row.member_count,
        total_flow_paise=row.total_flow_paise,
        topology=row.topology,
        shape_summary=row.shape_summary,
        top_reason_types=row.top_reason_types,
        created_at=row.created_at,
    )


def case_to_similar(case: C.ClosedCase, similarity: float, match_reason: str,
                    shape_nodes: list[dict[str, Any]], shape_edges: list[dict[str, Any]]) -> C.SimilarCaseResult:
    return C.SimilarCaseResult(
        case=case,
        similarity=round(float(similarity), 4),
        match_reason=match_reason,
        shape_nodes=shape_nodes,
        shape_edges=shape_edges,
    )


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        body["details"] = details
    return {"error": body}
