import numpy as np
import torch

from ml.federation.poisoning import PoisonConfig, apply_attack_to_weights, apply_label_flip, apply_update_attack
from ml.federation.server import build_strategy, run_inprocess_federation
from ml.federation.runner import subsample_data
from ml.federation.training import TrainConfig, evaluate_local, train_local
from ml.models.dp_engine import TwoTierDPConfig
from ml.models.gnn import FraudGNN
from ml.federation.client import BankNumPyClient


def test_poison_signflip_reverses_update():
    rng = np.random.default_rng(0)
    update = [np.ones((3, 3)), np.arange(9.0).reshape(3, 3)]
    poisoned = apply_update_attack(update, "signflip", 1.0, rng)
    for u, p in zip(update, poisoned):
        assert np.allclose(p, -u)


def test_poison_label_flip_rate():
    rng = np.random.default_rng(1)
    y = np.zeros(1000, dtype=int)
    flipped = apply_label_flip(y, 0.5, rng)
    rate = flipped.mean()
    assert 0.35 < rate < 0.65
    assert np.array_equal(apply_label_flip(y, 0.0, rng), y)


def test_poison_scaled_replacement_changes_direction():
    rng = np.random.default_rng(2)
    update = [np.ones(50)]
    poisoned = apply_update_attack(update, "scaled_replacement", 1.0, rng)
    cos = float(np.dot(poisoned[0], update[0]) / (np.linalg.norm(poisoned[0]) * np.linalg.norm(update[0])))
    assert cos < 0.9  # direction largely replaced


def test_poison_config_validation():
    import pytest
    with pytest.raises(ValueError):
        PoisonConfig(attack="nonsense", compromised_bank="B")
    with pytest.raises(ValueError):
        PoisonConfig(attack="signflip", compromised_bank="B", intensity=1.5)


def test_build_strategy_names():
    for name in ("fedavg", "krum", "multi_krum", "fed_trimmed_avg"):
        s = build_strategy(name, num_clients=4)
        assert s is not None
    import pytest
    with pytest.raises(ValueError):
        build_strategy("bogus", num_clients=4)


def test_inprocess_federation_runs(tiny_graphs):
    graphs = {b: g for b, g in sorted(tiny_graphs.items())[:2]}
    clients = []
    for i, (bank, bg) in enumerate(graphs.items()):
        from ml.data_prep.graph_builder import BankGraph
        sub = subsample_data(bg.data, 400, seed=i)
        small_bg = BankGraph(bank_id=bank, data=sub, token_list=bg.token_list[: int(sub.train_mask.sum())])
        clients.append(
            BankNumPyClient(small_bg, train_config=TrainConfig(local_epochs=1, seed=i),
                            dp_config=TwoTierDPConfig(enabled=False, epsilon="inf"), seed=i)
        )
    res = run_inprocess_federation(clients, "fed_trimmed_avg", num_rounds=2, checkpoints={2})
    assert res.rounds == 2
    assert len(res.history) == 2
    assert 0.0 <= res.history[-1]["auroc"] <= 1.0
    assert 2 in res.checkpoint_weights
    assert res.final_weights is not None


def test_train_local_with_dp_runs(tiny_graphs):
    bg = list(tiny_graphs.values())[0]
    from ml.data_prep.graph_builder import BankGraph
    sub = subsample_data(bg.data, 300, seed=0)
    small_bg = BankGraph(bank_id=bg.bank_id, data=sub, token_list=bg.token_list[: int(sub.train_mask.sum())])
    model = FraudGNN()
    engine_dp = __import__("ml.models.dp_engine", fromlist=["TwoTierDPEngine"]).TwoTierDPEngine(
        config=TwoTierDPConfig(epsilon=2.0, sample_rate=0.2)
    )
    result = train_local(model, small_bg.data, TrainConfig(local_epochs=1), dp_engine=engine_dp)
    assert result.samples > 0
    assert result.epsilon_spent > 0.0  # Tier-2 accountant tracked the release
    metrics = evaluate_local(model, small_bg.data)
    assert 0.0 <= metrics["auroc"] <= 1.0
