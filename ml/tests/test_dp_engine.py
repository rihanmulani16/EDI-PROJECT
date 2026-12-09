"""Required test: Tier-1 Opacus DP-SGD step on the LayerNorm classifier head."""

import numpy as np
import torch
from torch.utils.data import DataLoader, TensorDataset

from ml.models.dp_engine import TwoTierDPEngine, TwoTierDPConfig
from ml.models.gnn import MLPClassifierHead, assert_no_batchnorm


def test_opacus_layernorm_dp_step():
    torch.manual_seed(0)
    head = MLPClassifierHead()
    # LayerNorm, never BatchNorm
    assert_no_batchnorm(head)
    assert any(isinstance(m, torch.nn.LayerNorm) for m in head.modules())

    engine = TwoTierDPEngine(config=TwoTierDPConfig(epsilon=4.0, sample_rate=0.25))
    engine.validate_head(head)

    x = torch.randn(64, 64)
    y = (torch.rand(64) > 0.8).float()
    loader = DataLoader(TensorDataset(x, y), batch_size=16, shuffle=True)
    opt = torch.optim.Adam(head.parameters(), lr=1e-2)

    private_head, private_opt, private_loader = engine.wrap_head(head, opt, loader)
    assert private_head is not head  # Opacus-wrapped (GradSampleModule)

    steps = 0
    for xb, yb in private_loader:
        private_opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(private_head(xb), yb)
        loss.backward()
        # per-sample gradients exist on the wrapped module
        assert private_head.fc1.weight.grad_sample is not None
        private_opt.step()
        steps += 1
    assert steps >= 2

    # the wrapped module must not contain BatchNorm either
    assert_no_batchnorm(private_head)

    # Tier-2 encoder delta DP: clip + noise + RDP accounting
    encoder = torch.nn.Sequential(torch.nn.Linear(12, 64), torch.nn.LayerNorm(64))
    snap = engine.snapshot_encoder(encoder)
    with torch.no_grad():
        for p in encoder.parameters():
            p.add_(torch.randn_like(p) * 10.0)  # large delta -> must be clipped
    norm = engine.clip_and_noise_encoder_delta(encoder, snap)
    assert norm > 0
    assert engine.last_encoder_delta_norm == norm
    eps = engine.get_epsilon()
    assert eps > 0.0  # accountant has tracked the release

    # clipped delta norm must not exceed the configured clip norm by much
    delta_vecs = []
    for name, p in encoder.named_parameters():
        delta_vecs.append((p.data - snap[name]).reshape(-1))
    post = float(torch.norm(torch.cat(delta_vecs)))
    # after clipping to C and adding noise (sigma*C), the norm stays bounded in expectation
    assert post < 100.0


def test_dp_engine_disabled_is_noop():
    engine = TwoTierDPEngine(config=TwoTierDPConfig(epsilon="inf", enabled=False))
    head = MLPClassifierHead()
    loader = DataLoader(TensorDataset(torch.randn(8, 64), torch.zeros(8)), batch_size=4)
    opt = torch.optim.Adam(head.parameters())
    h2, o2, l2 = engine.wrap_head(head, opt, loader)
    assert h2 is head
    assert engine.get_epsilon() == 0.0
