import numpy as np
import torch

from ml.explainability.gnn_explain import explain_node
from ml.explainability.narrator import narrate, select_provider
from ml.explainability.reason_mapper import REASON_ORDER, build_reasons_for_ring, top_feature_attributions
from ml.explainability.validator import ZeroHallucinationValidator
from ml.models.gnn import FraudGNN


def test_reason_mapper_emits_contract_taxonomy():
    ring_ctx = {
        "ring_id": "ring_abcdef123456",
        "members": [
            {"token": "acc_" + "aa" * 16, "bank_id": "A", "role": "entry", "median_dwell_sec": 300,
             "total_in_paise": 50_000_000, "total_out_paise": 49_000_000, "in_degree": 1, "out_degree": 2,
             "new_payee_ratio": 0.9, "round_amount_ratio": 0.8, "dormant_days": 45,
             "hashed_device_id": "dev_0123456789abcdef"},
            {"token": "acc_" + "bb" * 16, "bank_id": "B", "role": "relay", "median_dwell_sec": 240,
             "total_in_paise": 25_000_000, "total_out_paise": 24_800_000, "in_degree": 1, "out_degree": 1,
             "new_payee_ratio": 0.2, "round_amount_ratio": 0.5, "dormant_days": 0,
             "hashed_device_id": "dev_0123456789abcdef"},
            {"token": "acc_" + "cc" * 16, "bank_id": "C", "role": "cash_out", "median_dwell_sec": 0,
             "total_in_paise": 24_800_000, "total_out_paise": 0, "in_degree": 2, "out_degree": 0,
             "new_payee_ratio": 0.1, "round_amount_ratio": 0.4, "dormant_days": 0,
             "hashed_device_id": None},
        ],
        "edges": [
            {"token_u": "acc_" + "aa" * 16, "token_v": "acc_" + "bb" * 16, "amount_paise": 25_000_000,
             "dwell_sec": 300, "forwarding_ratio": 0.98, "is_cross_bank": True,
             "hashed_device_id": "dev_0123456789abcdef", "channel": "P2P", "amount_bucket": "b3_1l_10l", "ts_epoch": 100},
            {"token_u": "acc_" + "bb" * 16, "token_v": "acc_" + "cc" * 16, "amount_paise": 24_800_000,
             "dwell_sec": 240, "forwarding_ratio": 0.99, "is_cross_bank": True,
             "hashed_device_id": None, "channel": "CASH_OUT", "amount_bucket": "b3_1l_10l", "ts_epoch": 500},
            {"token_u": "acc_" + "aa" * 16, "token_v": "acc_" + "cc" * 16, "amount_paise": 25_000_000,
             "dwell_sec": 260, "forwarding_ratio": 0.97, "is_cross_bank": True,
             "hashed_device_id": None, "channel": "P2P", "amount_bucket": "b3_1l_10l", "ts_epoch": 300},
        ],
        "risk_components": {"pass_through": 0.9, "velocity": 0.5, "cross_bank_spread": 1.0,
                            "amount_concentration": 0.7, "device_correlation": 0.8, "topology_match": 0.8},
        "topology": "chain",
        "banks_spanned": 3,
        "first_ts": 100,
        "last_ts": 500,
    }
    reasons = build_reasons_for_ring(ring_ctx)
    assert reasons, "no reasons produced"
    types = [r["reason_type"] for r in reasons]
    for t in types:
        assert t in REASON_ORDER
    assert "RAPID_PASS_THROUGH" in types
    assert "SHARED_DEVICE_CROSS_BANK" in types
    assert "CASH_OUT_TERMINAL" in types
    assert "RING_TOPOLOGY_MATCH" in types
    # every reason has evidence with unique ids and contract units
    seen = set()
    for r in reasons:
        assert r["evidence"], r
        for ev in r["evidence"]:
            assert ev["evidence_id"] not in seen
            seen.add(ev["evidence_id"])
            assert ev["unit"] in ("paise", "sec", "ratio", "count", "percent", "INR", "score", "none")
            assert ev["source"] in ("gnn_explainer", "shap", "ring_discovery", "ledger", "device_link", "rag")


def test_narrator_offline_falls_back_and_validates():
    assert select_provider() is None  # no API keys in CI
    reasons = [
        {
            "reason_type": "RAPID_PASS_THROUGH",
            "weight": 0.9,
            "headline": "rapid",
            "evidence": [
                {"evidence_id": "evd_a", "metric": "median_dwell_sec", "value": 300, "unit": "sec", "source": "ring_discovery"},
                {"evidence_id": "evd_b", "metric": "forwarding_ratio", "value": 0.98, "unit": "ratio", "source": "ledger"},
            ],
        }
    ]
    narrative = narrate(reasons, {"A", "B"}, {"acc_" + "aa" * 16})
    assert narrative["provider"] == "template"
    assert narrative["fallback_used"] is True
    assert narrative["validated"] is True
    evidence = {ev["evidence_id"]: ev for r in reasons for ev in r["evidence"]}
    result = ZeroHallucinationValidator(evidence, {"A", "B"}, {"acc_" + "aa" * 16}).validate(narrative["sentences"])
    assert result.ok, result.failures


def test_gnn_explainer_smoke(tiny_graphs):
    bg = list(tiny_graphs.values())[0]
    model = FraudGNN()
    torch.manual_seed(0)
    # find a trainable node with edges
    mask = bg.data.train_mask
    idxs = torch.where(mask)[0]
    node = int(idxs[0])
    explanation = explain_node(model, bg.data, node, epochs=5, seed=0)
    assert explanation.node_feature_mask.shape[1] == 12
    assert explanation.edge_mask.shape[0] == bg.data.edge_index.shape[1]
    assert 0.0 <= explanation.target_score <= 1.0


def test_top_feature_attributions_normalised():
    fused = top_feature_attributions(np.ones(12), np.ones(12))
    assert len(fused) == 12
    assert abs(sum(fused.values()) - 1.0) < 1e-6
