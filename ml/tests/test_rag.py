from ml.explainability.rag import (
    ClosedCase,
    HashingEmbedder,
    build_default_index,
    generate_case_corpus,
)


def test_case_corpus_composition():
    cases = generate_case_corpus()
    assert len(cases) == 220
    counts = {}
    for c in cases:
        counts[c.label] = counts.get(c.label, 0) + 1
    assert counts == {"confirmed_mule": 120, "false_positive": 80, "escalated_pending": 20}


def test_hashing_embedder_deterministic():
    emb = HashingEmbedder()
    a = emb.encode(["rapid pass through chain"])
    b = emb.encode(["rapid pass through chain"])
    assert a.shape == (1, 384)
    assert (a == b).all()
    import numpy as np
    norm = np.linalg.norm(a[0])
    assert abs(norm - 1.0) < 1e-5


def test_rag_index_search_returns_false_positives_too():
    index = build_default_index()
    assert index.label_counts()["false_positive"] == 80
    results = index.search("chain rapid pass through shared device", top_k=8)
    assert results, "no similar cases returned"
    labels = {c.label for c, _ in results}
    # retrieval pool contains false positives; they must not be filtered out
    all_labels = {c.label for c, _ in index.search("round amounts family settlement wedding", top_k=10)}
    assert "false_positive" in all_labels or "false_positive" in labels


def test_live_index_update():
    index = build_default_index()
    before = index.index.ntotal
    case = ClosedCase(
        case_id="case_live0000001",
        ring_id="ring_live0000001",
        label="confirmed_mule",
        outcome_action="freeze_account",
        decided_by="analyst_test",
        decided_at="2026-12-09T10:00:00Z",
        reason_text="Live decision case injected for index update test.",
        ring_risk=88,
        banks_spanned=3,
        member_count=5,
        total_flow_paise=123_000_000,
        topology="chain",
        shape_summary="Chain of five across three banks.",
        top_reason_types=["RAPID_PASS_THROUGH"],
        created_at="2026-12-09T10:00:00Z",
    )
    index.add_live_decision_case(case)
    assert index.index.ntotal == before + 1
    results = index.search("Live decision case injected", top_k=1)
    assert results[0][0].case_id == "case_live0000001"
