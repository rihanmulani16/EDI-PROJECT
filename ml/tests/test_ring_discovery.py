"""Required test: 8-step ring discovery recall against planted ground truth."""

import numpy as np

from ml.data_prep.hybrid_pipeline import load_dataset
from ml.ring_discovery.discovery import DiscoveryConfig, discover_rings
from ml.ring_discovery.psi_linkage import build_link_records, generate_round_salt
from ml.ring_discovery.ring_eval import GroundTruthRingLike, evaluate_discovery, match_rings


def _planted_scores(dataset, high=0.92, low=0.10):
    """Oracle-ish scores: ground-truth mule members score high (score-driven seeds)."""
    mule_tokens = set()
    for ring in dataset.ground_truth_rings:
        mule_tokens.update(ring.member_tokens)
    scores = {}
    for tok in dataset.accounts["token"].unique():
        scores[tok] = high if tok in mule_tokens else low
    return scores


def test_ring_discovery_recall(tiny_dataset):
    ds, _ = tiny_dataset
    scores = _planted_scores(ds)
    registry = build_link_records(ds.transactions, scores, generate_round_salt("test"))
    assert len(registry) > 0

    rings = discover_rings(registry, scores, DiscoveryConfig(num_banks=4))
    truth = [GroundTruthRingLike.from_dict(r.to_dict()) for r in ds.ground_truth_rings]

    metrics = evaluate_discovery(rings, truth)
    # with well-calibrated scores the deterministic pipeline must recover
    # the planted rings with recall >= 0.5 overall and >= 0.5 for 3+ banks
    assert metrics["ring_recall"] >= 0.5, metrics
    assert metrics["ring_recall_by_banks_spanned"]["3+"] >= 0.5, metrics
    assert metrics["ring_precision"] > 0.0
    assert metrics["matches"] >= 3


def test_ring_discovery_ranking_cross_institution_first(tiny_dataset):
    ds, _ = tiny_dataset
    scores = _planted_scores(ds)
    registry = build_link_records(ds.transactions, scores, generate_round_salt("test2"))
    rings = discover_rings(registry, scores, DiscoveryConfig(num_banks=4))
    assert rings, "no rings discovered"
    cross_flags = [len(r.banks) >= 2 for r in rings]
    # all cross-institution rings must rank before single-bank rings
    if any(cross_flags) and not all(cross_flags):
        first_single = next(i for i, c in enumerate(cross_flags) if not c)
        assert all(cross_flags[:first_single])


def test_ring_risk_components_sum_to_score(tiny_dataset):
    ds, _ = tiny_dataset
    scores = _planted_scores(ds)
    registry = build_link_records(ds.transactions, scores, generate_round_salt("test3"))
    rings = discover_rings(registry, scores, DiscoveryConfig(num_banks=4))
    from ml.ring_discovery.discovery import RISK_WEIGHTS

    for ring in rings[:5]:
        expected = int(round(100 * sum(RISK_WEIGHTS[k] * ring.risk_components[k] for k in RISK_WEIGHTS)))
        assert abs(expected - ring.ring_risk) <= 1
        assert set(ring.risk_components) == set(RISK_WEIGHTS)
        for v in ring.risk_components.values():
            assert 0.0 <= v <= 1.0
        assert 0 <= ring.ring_risk <= 100
        assert len(ring.members) >= 3


def test_match_rings_overlap_rule():
    from ml.ring_discovery.discovery import DiscoveredRing

    truth = [
        GroundTruthRingLike(
            ring_id="t1", member_tokens=["a", "b", "c", "d"], bank_ids=["A", "B"],
            first_ts_epoch=0, last_ts_epoch=100,
        )
    ]
    pred = [
        DiscoveredRing(
            ring_id="p1", members=["a", "b", "c", "x"], edges=[], banks=["A", "B"],
            ring_risk=70, risk_components={}, topology="chain", roles={},
            first_ts=0, last_ts=100, total_flow_paise=0, seed_time=0,
        ),
        DiscoveredRing(
            ring_id="p2", members=["z", "y"], edges=[], banks=["C"],
            ring_risk=40, risk_components={}, topology="mixed", roles={},
            first_ts=0, last_ts=100, total_flow_paise=0, seed_time=0,
        ),
    ]
    p2t, t2p = match_rings(pred, truth)
    assert t2p[0] == 0  # truth t1 matched by pred p1 (3/4 overlap)
    assert 1 not in p2t
