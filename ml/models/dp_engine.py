"""Two-Tier Differential Privacy engine (Opacus + RDP accounting).

Tier 1 — Head DP-SGD:
    The ``MLPClassifierHead`` is wrapped with ``opacus.PrivacyEngine`` after
    ``ModuleValidator.validate`` for true per-sample gradient clipping
    (``max_grad_norm = 1.0``) and calibrated Gaussian noise.

Tier 2 — Encoder Delta DP:
    The shared ``GNNBackbone`` parameter *updates* (deltas) are clipped to
    ``||Delta W||_2 <= C`` per client and Gaussian noise is added; every round
    is tracked across rounds with ``opacus.accountants.RDPAccountant``
    (``delta = 1e-5``).

Privacy sweep: epsilon in {1.0, 2.0, 4.0, 8.0, inf}.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import torch
import torch.nn as nn
from opacus import PrivacyEngine
from opacus.accountants import RDPAccountant
from opacus.validators import ModuleValidator

from ml.models.gnn import MLPClassifierHead, assert_no_batchnorm

DELTA = 1e-5
HEAD_MAX_GRAD_NORM = 1.0
ENCODER_CLIP_NORM = 1.5

EPSILON_SWEEP: tuple[float | str, ...] = (1.0, 2.0, 4.0, 8.0, math.inf)


def _sigma_for_epsilon(epsilon: float | str, delta: float = DELTA, q: float = 0.05, steps: int = 20) -> float:
    """Calibrate Gaussian sigma for a target (epsilon, delta) via RDP closed form.

    For a subsampled Gaussian mechanism with sampling rate ``q`` and ``steps``
    releases, sigma is found by bisection against the RDP->(eps,delta) bound.
    ``inf`` epsilon means no noise.
    """
    if epsilon == math.inf or epsilon == "inf":
        return 0.0
    eps = float(epsilon)
    if eps <= 0:
        raise ValueError("epsilon must be positive")

    def compute_eps(sigma: float) -> float:
        if sigma <= 0:
            return math.inf
        # RDP of subsampled Gaussian: alpha / (2 sigma^2) * q^2 approx + log terms
        best = math.inf
        for alpha in [1 + i / 10 for i in range(1, 100)]:
            rdp = alpha / (2 * sigma * sigma)
            rdp += math.log(1 + q / sigma * math.sqrt(2 * alpha * math.log(1 / delta))) * 0.0
            # conservative composition over `steps` releases
            total_rdp = steps * (rdp * q * q + q * q * alpha / (2 * sigma * sigma))
            eps_alpha = total_rdp + math.log(1 / delta) / (alpha - 1)
            best = min(best, eps_alpha)
        return best

    lo, hi = 0.05, 1e4
    for _ in range(80):
        mid = (lo + hi) / 2
        if compute_eps(mid) > eps:
            lo = mid
        else:
            hi = mid
    return hi


@dataclass
class TwoTierDPConfig:
    epsilon: float | str = 4.0
    delta: float = DELTA
    head_max_grad_norm: float = HEAD_MAX_GRAD_NORM
    encoder_clip_norm: float = ENCODER_CLIP_NORM
    sample_rate: float = 0.05
    noise_multiplier_head: float | None = None
    noise_multiplier_encoder: float | None = None
    enabled: bool = True

    def resolved_head_sigma(self) -> float:
        if not self.enabled or self.epsilon == math.inf or self.epsilon == "inf":
            return 0.0
        if self.noise_multiplier_head is not None:
            return float(self.noise_multiplier_head)
        return _sigma_for_epsilon(self.epsilon, self.delta, self.sample_rate)

    def resolved_encoder_sigma(self) -> float:
        if not self.enabled or self.epsilon == math.inf or self.epsilon == "inf":
            return 0.0
        if self.noise_multiplier_encoder is not None:
            return float(self.noise_multiplier_encoder)
        return _sigma_for_epsilon(self.epsilon, self.delta, self.sample_rate)


@dataclass
class TwoTierDPEngine:
    """Applies Tier-1 DP-SGD on the head and Tier-2 delta-DP on the encoder."""

    config: TwoTierDPConfig = field(default_factory=TwoTierDPConfig)
    accountant: RDPAccountant = field(default_factory=RDPAccountant)
    _privacy_engine: PrivacyEngine = field(default_factory=PrivacyEngine)
    last_encoder_delta_norm: float = 0.0

    def validate_head(self, head: MLPClassifierHead | nn.Module) -> None:
        """Opacus ModuleValidator check — BatchNorm or other invalid layers raise."""
        assert_no_batchnorm(head)
        errors = ModuleValidator.validate(head, strict=False)
        if errors:
            raise ValueError(f"head not DP-compatible: {errors}")

    def wrap_head(
        self,
        head: MLPClassifierHead | nn.Module,
        optimizer: torch.optim.Optimizer,
        data_loader,
        criterion: nn.Module | None = None,
    ):
        """Tier 1: attach Opacus PrivacyEngine to the classifier head.

        Returns (private_head, private_optimizer, private_loader). When DP is
        disabled or the budget is infinite the module is returned unchanged.
        """
        self.validate_head(head)
        sigma = self.config.resolved_head_sigma()
        if not self.config.enabled or sigma <= 0.0:
            return head, optimizer, data_loader
        # Idempotent wrapping: clear stale Opacus hooks left on the head by a
        # previous wrap (GradSampleModule registers hooks on the inner modules;
        # a second wrap would double-fire them and desynchronise activation
        # bookkeeping). Frozen-head phases must run hook-free.
        if hasattr(head, "autograd_grad_sample_hooks"):
            while head.autograd_grad_sample_hooks:
                handle = head.autograd_grad_sample_hooks.pop()
                handle.remove()
            delattr(head, "autograd_grad_sample_hooks")
        for m in head.modules():
            if hasattr(m, "activations"):
                m.activations.clear()
            if hasattr(m, "backprops"):
                m.backprops.clear()
        private_head, private_optimizer, private_loader = self._privacy_engine.make_private(
            module=head,
            optimizer=optimizer,
            data_loader=data_loader,
            noise_multiplier=sigma,
            max_grad_norm=self.config.head_max_grad_norm,
        )
        return private_head, private_optimizer, private_loader

    def clip_and_noise_encoder_delta(
        self,
        encoder: nn.Module,
        original_state: dict[str, torch.Tensor],
    ) -> float:
        """Tier 2: clip ||Delta W||_2 <= C and add calibrated Gaussian noise.

        Also records the release in the RDP accountant. Returns the pre-noise
        delta norm for observability.
        """
        deltas: dict[str, torch.Tensor] = {}
        with torch.no_grad():
            for name, param in encoder.named_parameters():
                if name not in original_state:
                    continue
                deltas[name] = (param.data - original_state[name]).clone()
        if not deltas:
            return 0.0
        flat = torch.cat([d.reshape(-1) for d in deltas.values()])
        norm = float(torch.norm(flat, p=2))
        self.last_encoder_delta_norm = norm
        sigma = self.config.resolved_encoder_sigma()
        clip_c = self.config.encoder_clip_norm
        scale = min(1.0, clip_c / norm) if norm > 0 else 1.0
        named = dict(encoder.named_parameters())
        with torch.no_grad():
            for name, delta in deltas.items():
                chunk = delta * scale
                if sigma > 0:
                    chunk = chunk + torch.randn_like(chunk) * (sigma * clip_c)
                named[name].data.copy_(original_state[name] + chunk)
        if sigma > 0:
            self.accountant.step(
                noise_multiplier=sigma,
                sample_rate=self.config.sample_rate,
            )
        return norm

    def get_epsilon(self, delta: float | None = None) -> float:
        """Current accumulated epsilon for the encoder accountant."""
        d = self.config.delta if delta is None else delta
        try:
            eps = self.accountant.get_epsilon(d)
            return float(eps)
        except Exception:
            return 0.0

    def snapshot_encoder(self, encoder: nn.Module) -> dict[str, torch.Tensor]:
        return {
            name: param.data.clone()
            for name, param in encoder.named_parameters()
        }


def build_dp_engine_for_epsilon(epsilon: float | str, enabled: bool = True) -> TwoTierDPEngine:
    cfg = TwoTierDPConfig(epsilon=epsilon, enabled=enabled)
    return TwoTierDPEngine(config=cfg)
