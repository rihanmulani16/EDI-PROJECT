"""All 14 OpenAPI endpoints + contract conformance."""

from __future__ import annotations

import json

from app import schemas_generated as C

RING_A = "ring_9f2c41a0b7d3"
RING_B = "ring_5c0ffee12345"
T1 = "acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c"


def test_get_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = C.HealthStatus(**r.json())
    assert body.status == "ok"
    assert body.contract_version == "1.0.0"
    assert body.rings_loaded == 2
    assert body.cases_indexed == 3


def test_list_rings(client):
    r = client.get("/api/rings")
    assert r.status_code == 200
    body = C.RingList(**r.json())
    assert body.total == 2
    # cross-institution first, then ring_risk desc
    assert body.rings[0].ring_id == RING_A
    assert body.rings[0].ring_risk == 87

    filtered = client.get("/api/rings", params={"bank": "C"}).json()
    assert filtered["total"] == 1 and filtered["rings"][0]["ring_id"] == RING_A

    band = client.get("/api/rings", params={"risk_band": "high"}).json()
    assert band["total"] == 1 and band["rings"][0]["ring_id"] == RING_B

    cross = client.get("/api/rings", params={"cross_bank_only": True}).json()
    assert cross["total"] == 2

    minp = client.get("/api/rings", params={"min_paise": 100_000_000}).json()
    assert minp["total"] == 1


def test_get_ring_detail(client):
    r = client.get(f"/api/rings/{RING_A}")
    assert r.status_code == 200
    body = C.RingDetail(**r.json())
    assert body.ring.ring_id == RING_A
    assert len(body.members) == 5
    assert len(body.edges) == 5
    assert body.reasons and body.reasons[0].reason_type == "RAPID_PASS_THROUGH"
    assert body.narrative.validated is True
    assert body.transactions

    missing = client.get("/api/rings/ring_deadbeef1234")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_get_lens_bank_view(client):
    r = client.get(f"/api/rings/{RING_A}/lens", params={"bank": "B"})
    assert r.status_code == 200
    body = C.RingLens(**r.json())
    assert body.view == "bank"
    assert body.privacy_redacted is True
    assert body.fragmented_components_count >= 1
    assert "redacted stubs" in body.banner
    stubs = [n for n in body.nodes if isinstance(n, C.ExternalCounterpartyStub) or getattr(n, "stub_id", None)]
    assert stubs, "external nodes must be stubbed"


def test_get_account(client):
    r = client.get(f"/api/accounts/{T1}")
    assert r.status_code == 200
    body = C.AccountProfile(**r.json())
    assert body.token == T1
    assert body.privacy_redacted is False
    assert body.shap_attribution

    red = client.get(f"/api/accounts/{T1}", params={"perspective_bank": "C"}).json()
    assert red["privacy_redacted"] is True
    assert red["shap_attribution"] == []
    assert red["privacy_notice"]

    assert client.get("/api/accounts/acc_" + "0" * 32).status_code == 404


def test_get_similar_cases(client):
    r = client.get(f"/api/rings/{RING_A}/similar", params={"top_k": 3})
    assert r.status_code == 200
    body = C.SimilarCaseList(**r.json())
    assert body.ring_id == RING_A
    assert len(body.results) >= 1
    labels = [res.case.label for res in body.results]
    assert all(l in ("confirmed_mule", "false_positive", "escalated_pending") for l in labels)


def test_list_decisions_structure(client):
    r = client.get("/api/decisions")
    assert r.status_code == 200
    body = C.DecisionList(**r.json())
    assert body.total >= 0
    for d in body.decisions:
        assert d.decision_id.startswith("dec_")
        assert len(d.reason) >= 10


def test_list_cases(client):
    r = client.get("/api/cases")
    assert r.status_code == 200
    body = C.CaseList(**r.json())
    assert body.total == 3
    assert body.label_counts.false_positive == 1
    q = client.get("/api/cases", params={"q": "wedding"}).json()
    assert q["total"] == 1
    lab = client.get("/api/cases", params={"label": "confirmed_mule"}).json()
    assert lab["total"] == 1


def test_get_metrics(client):
    r = client.get("/api/metrics")
    assert r.status_code == 200
    body = C.EvaluationMetrics(**r.json())
    assert len(body.three_arm.arms) == 3
    assert len(body.privacy_tradeoff) == 5


def test_ground_truth_requires_evaluator(client, evaluator_headers):
    denied = client.get(f"/api/sim/ground-truth/{RING_A}")
    assert denied.status_code == 403
    ok = client.get(f"/api/sim/ground-truth/{RING_A}", headers=evaluator_headers)
    assert ok.status_code == 200
    body = C.GroundTruthRing(**ok.json())
    assert body.ring_id == RING_A
    assert body.label == "mule_ring"
