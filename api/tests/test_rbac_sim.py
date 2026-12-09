"""Required test: evaluator RBAC on /api/sim/* + SSE headers."""

from __future__ import annotations

import json

from app import schemas_generated as C

RING_A = "ring_9f2c41a0b7d3"
EVALUATOR_HEADERS = {"X-FraudMesh-Role": "evaluator", "X-Evaluator-Token": "fraudmesh-evaluator-token"}


def test_evaluator_rbac(client):
    # no headers -> 403
    r = client.post("/api/sim/inject-ring", json={
        "topology": "chain", "banks_spanned": 3, "member_count": 4, "total_flow_paise": 5_000_000,
    })
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"

    # analyst role -> 403
    r = client.post("/api/sim/inject-ring", json={
        "topology": "chain", "banks_spanned": 3, "member_count": 4, "total_flow_paise": 5_000_000,
    }, headers={"X-FraudMesh-Role": "analyst"})
    assert r.status_code == 403

    # evaluator role with wrong token -> 403
    r = client.post("/api/sim/inject-ring", json={
        "topology": "chain", "banks_spanned": 3, "member_count": 4, "total_flow_paise": 5_000_000,
    }, headers={"X-FraudMesh-Role": "evaluator", "X-Evaluator-Token": "wrong"})
    assert r.status_code == 403

    # poison + ground-truth endpoints guarded identically
    assert client.post("/api/sim/poison", json={
        "attack": "signflip", "compromised_bank": "B", "intensity": 0.5,
    }).status_code == 403
    assert client.get(f"/api/sim/ground-truth/{RING_A}").status_code == 403

    # unknown role rejected
    r = client.get("/api/rings", headers={"X-FraudMesh-Role": "root"})
    assert r.status_code == 403


def test_sim_inject_ring(client, evaluator_headers):
    r = client.post(
        "/api/sim/inject-ring",
        json={
            "topology": "chain",
            "banks_spanned": 3,
            "member_count": 5,
            "total_flow_paise": 250_000_000,
            "dwell_sec": 300,
            "ring_risk_target": 85,
        },
        headers=evaluator_headers,
    )
    assert r.status_code == 202, r.text
    body = C.InjectRingResponse(**r.json())
    assert body.accepted is True
    assert body.ring_id and body.ring_id.startswith("ring_")

    # injected ring appears in the queue
    listing = client.get("/api/rings").json()
    ids = [x["ring_id"] for x in listing["rings"]]
    assert body.ring_id in ids

    detail = client.get(f"/api/rings/{body.ring_id}").json()
    assert detail["ring"]["member_count"] == 5
    assert detail["ring"]["banks_spanned"] == 3


def test_sim_poison_live_comparison(client, evaluator_headers):
    r = client.post(
        "/api/sim/poison",
        json={"attack": "signflip", "compromised_bank": "B", "intensity": 0.8},
        headers=evaluator_headers,
    )
    assert r.status_code == 200, r.text
    body = C.PoisonResponse(**r.json())
    assert body.accepted is True
    assert 0.0 <= body.fedavg_auroc_estimate <= 1.0
    assert 0.0 <= body.trimmed_mean_auroc_estimate <= 1.0


def test_sse_headers(client):
    with client.stream("GET", "/api/stream/rings") as response:
        assert response.status_code == 200
        assert response.headers["x-accel-buffering"] == "no"
        assert response.headers["cache-control"] == "no-cache, no-transform"
        assert response.headers["connection"].lower() == "keep-alive"
        assert response.headers["content-type"].startswith("text/event-stream")

        # the first frame arrives immediately and is a valid StreamEvent
        lines = []
        for chunk in response.iter_lines():
            lines.append(chunk)
            if chunk == "":
                break
        frame = "\n".join(lines)
        assert frame.startswith("event: keepalive")
        data_line = next(l for l in lines if l.startswith("data: "))
        event = json.loads(data_line[len("data: "):])
        parsed = C.StreamEvent(**event)
        assert parsed.type.value == "keepalive" if hasattr(parsed.type, "value") else parsed.type == "keepalive"
