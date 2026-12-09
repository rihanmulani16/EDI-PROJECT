"""Required test: bank lens privacy redaction."""

from __future__ import annotations

import re

from app import schemas_generated as C

RING_A = "ring_9f2c41a0b7d3"
T1 = "acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c"  # bank A entry
T2 = "acc_1a2b3c4d5e6f70819203a4b5c6d7e8f9"  # bank B relay


def test_lens_privacy_redaction(client):
    r = client.get(f"/api/rings/{RING_A}/lens", params={"bank": "B", "view": "bank"})
    assert r.status_code == 200
    body = C.RingLens(**r.json())

    assert body.privacy_redacted is True
    assert body.perspective_bank == "B"

    local_tokens = set()
    stub_ids = set()
    for node in body.nodes:
        if hasattr(node, "token"):
            local_tokens.add(node.token)
            assert node.bank_id == "B"  # only own-bank members are full nodes
        else:
            assert node.privacy_redacted is True
            stub_ids.add(node.stub_id)
            assert re.match(r"^ext_[0-9a-f]{8,16}$", node.stub_id)
            # stubs never carry a raw account token
            assert not hasattr(node, "token") or getattr(node, "token", None) is None

    assert T2 in local_tokens
    assert T1 not in local_tokens  # external account identity is not exposed

    raw = r.text
    # the external account's pseudonymous token must not leak anywhere in the lens payload
    assert T1 not in raw

    # external-to-external edges hidden (A->C and C->A in the fixture)
    edge_endpoints = set()
    for e in body.edges:
        edge_endpoints.add(e.token_u)
        edge_endpoints.add(e.token_v)
    assert body.hidden_edge_count >= 1
    for endpoint in edge_endpoints:
        assert endpoint in local_tokens or endpoint in stub_ids

    # fragmentation quantified and explained
    assert body.fragmented_components_count >= 1
    assert str(body.fragmented_components_count) in body.banner


def test_lens_federation_view_requires_role(client):
    denied = client.get(f"/api/rings/{RING_A}/lens", params={"bank": "A", "view": "federation"})
    assert denied.status_code == 403
    ok = client.get(
        f"/api/rings/{RING_A}/lens",
        params={"bank": "A", "view": "federation"},
        headers={"X-FraudMesh-Role": "lead"},
    )
    assert ok.status_code == 200
    body = C.RingLens(**ok.json())
    assert body.privacy_redacted is False
    assert body.hidden_edge_count == 0
    assert len(body.edges) == 5


def test_account_cross_bank_redaction(client):
    r = client.get(f"/api/accounts/{T1}", params={"perspective_bank": "B"})
    assert r.status_code == 200
    body = C.AccountProfile(**r.json())
    assert body.privacy_redacted is True
    assert body.shap_attribution == [] or body.shap_attribution is None
    assert body.privacy_notice and "redaction" in body.privacy_notice.lower()
    for cp in body.counterparties:
        if hasattr(cp, "stub_id"):
            assert cp.privacy_redacted is True
