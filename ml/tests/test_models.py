import pytest
import torch

from ml.models.gnn import (
    FocalLoss,
    FraudGNN,
    GNNBackbone,
    MLPClassifierHead,
    assert_no_batchnorm,
    NODE_FEATURE_DIM,
)


def test_backbones_have_layernorm_never_batchnorm():
    for family in ("private_graphsage", "private_gatv2"):
        backbone = GNNBackbone(family=family)
        head = MLPClassifierHead()
        assert_no_batchnorm(backbone)
        assert_no_batchnorm(head)
        assert any(isinstance(m, torch.nn.LayerNorm) for m in backbone.modules())
        assert any(isinstance(m, torch.nn.LayerNorm) for m in head.modules())
    with pytest.raises(AssertionError):
        bad = torch.nn.Sequential(torch.nn.Linear(4, 4), torch.nn.BatchNorm1d(4))
        assert_no_batchnorm(bad)


def test_model_forward_shapes():
    torch.manual_seed(0)
    x = torch.randn(10, NODE_FEATURE_DIM)
    edge_index = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 4]], dtype=torch.long)
    for family in ("private_graphsage", "private_gatv2"):
        model = FraudGNN(family=family)
        out = model(x, edge_index)
        assert out.shape == (10,)
        emb = model.embed(x, edge_index)
        assert emb.shape == (10, 64)


def test_focal_loss_downweights_easy_examples():
    loss_fn = FocalLoss(alpha=0.75, gamma=2.0)
    hard = loss_fn(torch.tensor([0.0]), torch.tensor([1.0]))
    easy = loss_fn(torch.tensor([5.0]), torch.tensor([1.0]))
    assert hard > easy
    # alpha weighting: positives weighted 0.75
    assert float(hard) > 0


def test_unknown_family_rejected():
    with pytest.raises(ValueError):
        GNNBackbone(family="graphsage_plain")
