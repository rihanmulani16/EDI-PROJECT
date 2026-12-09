"""/api/rings* — queue, detail, privacy lens, similar cases."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas_generated as C
from app.db import (
    DecisionRow,
    NarrativeRow,
    ReasonRow,
    RingEdgeRow,
    RingMemberRow,
    RingRow,
    TransactionRow,
)
from app.routes.common import ApiError, get_role, get_session
from app.services import rag_service
from app.services.serializers import (
    case_to_similar,
    row_to_decision,
    row_to_edge,
    row_to_lens_edge,
    row_to_member,
    row_to_reason,
    row_to_ring,
    row_to_transaction,
    stub_id_for,
)

router = APIRouter(tags=["rings"])


@router.get("/api/rings", response_model=C.RingList)
def list_rings(
    session: Session = Depends(get_session),
    bank: str | None = Query(default=None, pattern="^[A-F]$"),
    risk_band: str | None = Query(default=None),
    status: str | None = Query(default=None),
    min_paise: int | None = Query(default=None, ge=0),
    cross_bank_only: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort: str = Query(default="ring_risk_desc"),
) -> C.RingList:
    rows = session.execute(select(RingRow)).scalars().all()
    items = list(rows)
    if bank is not None:
        items = [r for r in items if bank in r.bank_ids]
    if risk_band is not None:
        items = [r for r in items if r.risk_band == risk_band]
    if status is not None:
        items = [r for r in items if r.status == status]
    if min_paise is not None:
        items = [r for r in items if r.total_flow_paise >= min_paise]
    if cross_bank_only:
        items = [r for r in items if r.is_cross_institution]

    if sort == "total_flow_desc":
        items.sort(key=lambda r: (-r.total_flow_paise, -r.ring_risk))
    elif sort == "recent":
        items.sort(key=lambda r: r.created_at, reverse=True)
    else:
        items.sort(key=lambda r: (0 if r.is_cross_institution else 1, -r.ring_risk, -r.total_flow_paise))

    total = len(items)
    page = items[offset : offset + limit]
    return C.RingList(rings=[row_to_ring(r) for r in page], total=total, limit=limit, offset=offset)


def _load_ring_or_404(session: Session, ring_id: str) -> RingRow:
    row = session.get(RingRow, ring_id)
    if row is None:
        raise ApiError(404, "not_found", f"ring not found: {ring_id}")
    return row


@router.get("/api/rings/{ring_id}", response_model=C.RingDetail)
def get_ring(ring_id: str, session: Session = Depends(get_session)) -> C.RingDetail:
    ring = _load_ring_or_404(session, ring_id)
    members = session.execute(select(RingMemberRow).where(RingMemberRow.ring_id == ring_id)).scalars().all()
    edges = session.execute(select(RingEdgeRow).where(RingEdgeRow.ring_id == ring_id)).scalars().all()
    reasons = session.execute(select(ReasonRow).where(ReasonRow.ring_id == ring_id)).scalars().all()
    decisions = session.execute(select(DecisionRow).where(DecisionRow.ring_id == ring_id)).scalars().all()

    edge_tx_ids = {e.tx_id for e in edges}
    txs = [
        t
        for t in session.execute(select(TransactionRow)).scalars().all()
        if t.tx_id in edge_tx_ids or t.ring_id == ring_id
    ]

    narrative_row = session.get(NarrativeRow, ring_id)
    if narrative_row is not None:
        narrative = C.Narrative(**narrative_row.payload)
    else:
        reasons_models = [row_to_reason(r) for r in reasons] or [
            C.Reason(
                reason_id=f"rsn_ring_topology_match_{ring_id[-4:]}",
                reason_type="RING_TOPOLOGY_MATCH",
                weight=0.5,
                headline="Ring shape matches known mule topologies",
                evidence=[
                    C.EvidenceItem(
                        evidence_id=f"evd_topo_{ring_id[-6:]}",
                        metric="topology_match_score",
                        value=float(ring.risk_components.get("topology_match", 0.5)),
                        unit="score",
                        subject_token=None,
                        bank_id=None,
                        source="ring_discovery",
                    )
                ],
            )
        ]
        narrative = rag_service.narrate_for_reasons(
            [r.model_dump(mode="json") for r in reasons_models],
            set(ring.bank_ids),
            {m.token for m in members},
        )

    return C.RingDetail(
        ring=row_to_ring(ring),
        members=[row_to_member(m) for m in members],
        edges=[row_to_edge(e) for e in edges],
        transactions=[row_to_transaction(t) for t in txs],
        reasons=[row_to_reason(r) for r in reasons][:9],
        narrative=narrative,
        decision_history=[row_to_decision(d) for d in decisions],
    )


@router.get("/api/rings/{ring_id}/lens", response_model=C.RingLens)
def get_ring_lens(
    ring_id: str,
    bank: str = Query(pattern="^[A-F]$"),
    view: str = Query(default="bank"),
    session: Session = Depends(get_session),
    role: str = Depends(get_role),
) -> C.RingLens:
    ring = _load_ring_or_404(session, ring_id)
    if view not in ("bank", "federation"):
        raise ApiError(400, "validation_error", "view must be bank or federation")
    if view == "federation" and role not in ("lead", "evaluator"):
        raise ApiError(403, "forbidden", "federation lens view requires role lead or evaluator")

    members = session.execute(select(RingMemberRow).where(RingMemberRow.ring_id == ring_id)).scalars().all()
    edges = session.execute(select(RingEdgeRow).where(RingEdgeRow.ring_id == ring_id)).scalars().all()

    if view == "federation":
        return C.RingLens(
            ring_id=ring_id,
            perspective_bank=bank,
            view="federation",
            nodes=[row_to_member(m) for m in members],
            edges=[row_to_lens_edge(e, e.token_u, e.token_v) for e in edges],
            fragmented_components_count=1,
            privacy_redacted=False,
            banner="Federation view: full cross-institution ring visible to lead/evaluator roles.",
            hidden_edge_count=0,
        )

    local = [m for m in members if m.bank_id == bank]
    external = [m for m in members if m.bank_id != bank]
    local_tokens = {m.token for m in local}
    ext_stub = {m.token: stub_id_for(ring_id, m.token, bank) for m in external}

    nodes: list[C.RingMember | C.ExternalCounterpartyStub] = [row_to_member(m) for m in local]
    for m in external:
        nodes.append(
            C.ExternalCounterpartyStub(
                stub_id=ext_stub[m.token],
                bank_id=m.bank_id,
                privacy_redacted=True,
                local_risk=round(float(m.local_risk), 4),
            )
        )

    visible_edges = []
    hidden_edge_count = 0
    for e in edges:
        u_local = e.token_u in local_tokens
        v_local = e.token_v in local_tokens
        if not u_local and not v_local:
            hidden_edge_count += 1  # external-to-external: never shown
            continue
        u_ref = e.token_u if u_local else ext_stub[e.token_u]
        v_ref = e.token_v if v_local else ext_stub[e.token_v]
        visible_edges.append(row_to_lens_edge(e, u_ref, v_ref))

    # fragmentation: weakly connected components over the visible node set
    parent = {n_id: n_id for n_id in [m.token for m in local] + list(ext_stub.values())}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for e in visible_edges:
        if e.token_u in parent and e.token_v in parent:
            union(e.token_u, e.token_v)
    fragments = len({find(x) for x in parent}) if parent else 1

    n_hidden_members = len(external)
    banner = (
        f"Bank lens: {n_hidden_members} of {len(members)} ring accounts are held at other institutions "
        f"and appear as redacted stubs. External-to-external edges are hidden, splitting the ring "
        f"into {fragments} visible fragment(s)."
    )
    return C.RingLens(
        ring_id=ring_id,
        perspective_bank=bank,
        view="bank",
        nodes=nodes,
        edges=visible_edges,
        fragmented_components_count=max(1, fragments),
        privacy_redacted=True,
        banner=banner,
        hidden_edge_count=hidden_edge_count,
    )


@router.get("/api/rings/{ring_id}/similar", response_model=C.SimilarCaseList)
def get_similar_cases(
    ring_id: str,
    top_k: int = Query(default=3, ge=1, le=10),
    session: Session = Depends(get_session),
) -> C.SimilarCaseList:
    ring = _load_ring_or_404(session, ring_id)
    reasons = session.execute(select(ReasonRow).where(ReasonRow.ring_id == ring_id)).scalars().all()
    results = rag_service.similar_cases_for_ring(
        ring_summary=ring.summary,
        topology=ring.topology,
        reason_types=[r.reason_type for r in reasons],
        banks_spanned=ring.banks_spanned,
        member_count=ring.member_count,
        top_k=top_k,
    )
    out = []
    for case, score in results:
        case_model = C.ClosedCase(
            case_id=case.case_id,
            ring_id=case.ring_id,
            label=case.label,
            outcome_action=case.outcome_action,
            decided_by=case.decided_by,
            decided_at=case.decided_at,
            reason_text=case.reason_text,
            ring_risk=case.ring_risk,
            banks_spanned=case.banks_spanned,
            member_count=case.member_count,
            total_flow_paise=case.total_flow_paise,
            topology=case.topology,
            shape_summary=case.shape_summary,
            top_reason_types=case.top_reason_types,
            created_at=case.created_at,
        )
        out.append(
            case_to_similar(
                case_model,
                score,
                match_reason=f"Shared {case.topology.replace('_', ' ')} shape and overlapping reason taxonomy.",
                shape_nodes=case.shape_nodes or [{"id": "n0", "bank_id": "A", "role": "entry"}],
                shape_edges=case.shape_edges or [],
            )
        )
    return C.SimilarCaseList(ring_id=ring_id, results=out)
