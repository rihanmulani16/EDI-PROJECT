"""FraudMesh GNN models: PrivateGraphSAGE, PrivateGATv2, FocalLoss.

CRITICAL DP constraint: **never** use ``BatchNorm`` inside DP-trained GNNs —
Opacus rejects ``BatchNorm`` because batch statistics couple per-sample
gradients. Every normalisation layer here is ``torch.nn.LayerNorm``.

Architecture (frozen):
    GNNBackbone: 2 message-passing layers (12 -> 64 -> 64) with LayerNorm and
    residual skips.
    MLPClassifierHead: Linear(64,32) -> LayerNorm -> ReLU -> Dropout -> Linear(32,1).
    Training objective: FocalLoss(alpha=0.75, gamma=2.0) for severe class imbalance.
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import GATv2Conv, SAGEConv

NODE_FEATURE_DIM = 12
EDGE_FEATURE_DIM = 6
HIDDEN_DIM = 64
HEAD_HIDDEN = 32


class _SAGEBlock(nn.Module):
    """One PrivateGraphSAGE message-passing block with LayerNorm + residual."""

    def __init__(self, in_dim: int, out_dim: int):
        super().__init__()
        self.conv = SAGEConv(in_dim, out_dim)
        self.norm = nn.LayerNorm(out_dim)
        self.residual = nn.Linear(in_dim, out_dim) if in_dim != out_dim else nn.Identity()

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.conv(x, edge_index)
        h = self.norm(h)
        return F.relu(h + self.residual(x))


class _GATv2Block(nn.Module):
    """One PrivateGATv2 block (single head) with LayerNorm + residual."""

    def __init__(self, in_dim: int, out_dim: int, heads: int = 1):
        super().__init__()
        self.conv = GATv2Conv(in_dim, out_dim, heads=heads, concat=False)
        self.norm = nn.LayerNorm(out_dim)
        self.residual = nn.Linear(in_dim, out_dim) if in_dim != out_dim else nn.Identity()

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.conv(x, edge_index)
        h = self.norm(h)
        return F.relu(h + self.residual(x))


class GNNBackbone(nn.Module):
    """Shared GNN encoder: 12 -> 64 -> 64, two message-passing layers, LayerNorm only."""

    def __init__(self, family: str = "private_graphsage", in_dim: int = NODE_FEATURE_DIM,
                 hidden_dim: int = HIDDEN_DIM):
        super().__init__()
        if family not in ("private_graphsage", "private_gatv2"):
            raise ValueError(f"unknown model family: {family}")
        self.family = family
        block_cls = _SAGEBlock if family == "private_graphsage" else _GATv2Block
        self.layer1 = block_cls(in_dim, hidden_dim)
        self.layer2 = block_cls(hidden_dim, hidden_dim)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.layer1(x, edge_index)
        h = self.layer2(h, edge_index)
        return h


class MLPClassifierHead(nn.Module):
    """Linear(64,32) -> LayerNorm -> ReLU -> Dropout -> Linear(32,1)."""

    def __init__(self, in_dim: int = HIDDEN_DIM, hidden_dim: int = HEAD_HIDDEN, dropout: float = 0.1):
        super().__init__()
        self.fc1 = nn.Linear(in_dim, hidden_dim)
        self.norm = nn.LayerNorm(hidden_dim)
        self.dropout = nn.Dropout(dropout)
        self.fc2 = nn.Linear(hidden_dim, 1)

    def forward(self, h: torch.Tensor) -> torch.Tensor:
        h = self.fc1(h)
        h = self.norm(h)
        h = F.relu(h)
        h = self.dropout(h)
        return self.fc2(h).squeeze(-1)


class FraudGNN(nn.Module):
    """Backbone + head composition (head detachable for Tier-1 DP-SGD)."""

    def __init__(self, family: str = "private_graphsage", dropout: float = 0.1):
        super().__init__()
        self.backbone = GNNBackbone(family=family)
        self.head = MLPClassifierHead(dropout=dropout)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        return self.head(self.backbone(x, edge_index))

    def embed(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        return self.backbone(x, edge_index)


class FocalLoss(nn.Module):
    """Focal Loss (Lin et al. 2017) for severe class imbalance.

    FL(p_t) = -alpha_t (1 - p_t)^gamma log(p_t), alpha=0.75, gamma=2.0 by default.
    """

    def __init__(self, alpha: float = 0.75, gamma: float = 2.0):
        super().__init__()
        self.alpha = alpha
        self.gamma = gamma

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        targets = targets.float()
        p = torch.sigmoid(logits)
        ce = F.binary_cross_entropy_with_logits(logits, targets, reduction="none")
        p_t = p * targets + (1 - p) * (1 - targets)
        alpha_t = self.alpha * targets + (1 - self.alpha) * (1 - targets)
        loss = alpha_t * (1 - p_t) ** self.gamma * ce
        return loss.mean()


def assert_no_batchnorm(module: nn.Module) -> None:
    """Guard used by tests and DP setup: DP-trained nets must not contain BatchNorm."""
    for name, child in module.named_modules():
        if isinstance(child, nn.modules.batchnorm._BatchNorm):
            raise AssertionError(f"BatchNorm module found in DP-trained network: {name}")
