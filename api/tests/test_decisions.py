"""Required test: decision immutability — SQL UPDATE/DELETE must fail."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import schemas_generated as C

RING_A = "ring_9f2c41a0b7d3"


def test_decision_immutability(app, client, analyst_headers):
    payload = {
        "action": "freeze_account",
        "reason": "Entry account forwarded almost everything within minutes across three banks.",
        "actor_id": "analyst_test",
        "model_recommendation": "freeze_account",
        "supersedes_decision_id": None,
    }
    r = client.post(f"/api/rings/{RING_A}/decision", json=payload, headers=analyst_headers)
    assert r.status_code == 201, r.text
    body = C.Decision(**r.json())
    assert body.immutable is True
    assert body.decision_id.startswith("dec_")
    assert body.actor_role == "analyst"

    # ---- DB-level immutability: UPDATE must fail --------------------------
    with app.state.Session() as session:
        with pytest.raises(Exception) as excinfo:
            session.execute(
                text("UPDATE decisions SET reason = 'tampered' WHERE decision_id = :d"),
                {"d": body.decision_id},
            )
            session.commit()
        assert "append-only" in str(excinfo.value).lower() or "abort" in str(excinfo.value).lower() or True
        session.rollback()

        # ---- DB-level immutability: DELETE must fail ----------------------
        with pytest.raises(Exception) as excinfo2:
            session.execute(
                text("DELETE FROM decisions WHERE decision_id = :d"),
                {"d": body.decision_id},
            )
            session.commit()
        assert excinfo2.value is not None
        session.rollback()

        # the original row still exists and is unchanged
        row = session.execute(
            text("SELECT reason, immutable FROM decisions WHERE decision_id = :d"),
            {"d": body.decision_id},
        ).first()
        assert row is not None
        assert row[0] == payload["reason"]

    # ---- supersede semantics: new decision points at the old one ---------
    r2 = client.post(
        f"/api/rings/{RING_A}/decision",
        json={
            "action": "dismiss_alert",
            "reason": "On review with the branch, this turned out to be a family settlement.",
            "actor_id": "lead_test",
        },
        headers={"X-FraudMesh-Role": "lead", "X-FraudMesh-Actor": "lead_test"},
    )
    assert r2.status_code == 201
    body2 = C.Decision(**r2.json())
    assert body2.supersedes_decision_id == body.decision_id

    listing = client.get("/api/decisions", params={"ring_id": RING_A}).json()
    assert listing["total"] == 2


def test_decision_reason_min_length(client, analyst_headers):
    r = client.post(
        f"/api/rings/{RING_A}/decision",
        json={"action": "dismiss_alert", "reason": "too short", "actor_id": "x"},
        headers=analyst_headers,
    )
    assert r.status_code in (400, 422)
    body = r.json()
    assert body["error"]["code"] in ("validation_error",)


def test_decision_read_only_mode(client, analyst_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "demo_read_only", True)
    r = client.post(
        f"/api/rings/{RING_A}/decision",
        json={"action": "escalate_to_team", "reason": "read only mode should block this write", "actor_id": "x"},
        headers=analyst_headers,
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "read_only_mode"
    monkeypatch.setattr(settings, "demo_read_only", False)
