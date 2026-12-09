import numpy as np

from ml.data_prep.graph_builder import EDGE_FEATURE_NAMES, NODE_FEATURE_NAMES, build_bank_graphs
from ml.data_prep.hybrid_pipeline import load_dataset
from ml.data_prep.synthetic_upi_twin import generate_synthetic_twin


def test_synthetic_twin_deterministic():
    a = generate_synthetic_twin(seed=5, num_accounts=500, num_transactions=2000, num_planted_rings=4)
    b = generate_synthetic_twin(seed=5, num_accounts=500, num_transactions=2000, num_planted_rings=4)
    assert a.transactions.equals(b.transactions)
    assert a.accounts.equals(b.accounts)
    assert [r.to_dict() for r in a.ground_truth_rings] == [r.to_dict() for r in b.ground_truth_rings]


def test_synthetic_twin_planted_ring_properties():
    ds = generate_synthetic_twin(seed=9, num_accounts=1000, num_transactions=4000, num_planted_rings=8)
    assert len(ds.ground_truth_rings) == 8
    for ring in ds.ground_truth_rings:
        assert len(ring.member_tokens) >= 3
        assert len(ring.bank_ids) >= 2  # cross-bank by construction
        lo, hi = ring.forwarding_ratio_range
        assert 0.85 <= lo <= hi <= 1.0
        dlo, dhi = ring.dwell_range_sec
        assert 60 <= dlo <= dhi <= 901


def test_hybrid_pipeline_fallback_provenance():
    ds, prov = load_dataset(raw_dir="/nonexistent", num_accounts=300, num_transactions=900, num_planted_rings=3)
    assert prov["source"] == "synthetic_fallback"
    assert prov["calibration"] is not None
    assert prov["calibration"]["source"] in ("default_literature_prior", "ieee_cis_empirical")


def test_graph_builder_feature_contract(tiny_dataset):
    ds, _ = tiny_dataset
    graphs = build_bank_graphs(ds.accounts, ds.transactions)
    assert graphs, "no graphs built"
    for bg in graphs.values():
        d = bg.data
        assert d.x.shape[1] == 12
        assert d.edge_attr.shape[1] == 6 if d.edge_attr.numel() else True
        assert len(bg.feature_names) == 12
        assert bg.feature_names == NODE_FEATURE_NAMES
        assert bg.edge_feature_names == EDGE_FEATURE_NAMES
        # features normalised to [0, 1]
        x = d.x.numpy()
        assert np.all(x >= 0.0) and np.all(x <= 1.0)
        assert d.train_mask.sum() == len(bg.token_list) or d.train_mask.sum() <= d.num_nodes
        # stubs never trainable
        assert int(d.train_mask.sum()) == len(bg.token_list)


def test_graph_builder_isolation_no_cross_bank_nodes_shared(tiny_dataset):
    ds, _ = tiny_dataset
    graphs = build_bank_graphs(ds.accounts, ds.transactions)
    # each bank's token_list is disjoint (raw cross-bank data never leaves the local graph)
    all_tokens = []
    for bg in graphs.values():
        all_tokens.extend(bg.token_list)
    assert len(all_tokens) == len(set(all_tokens))
