"""Local per-bank training and evaluation loops (shared by Flower clients and the runner).

Two-phase local step (per spec):
    Phase A (Tier-1 DP-SGD head): freeze the encoder, cache node embeddings,
    train ``MLPClassifierHead`` with Opacus per-sample gradient clipping and
    Gaussian noise (Focal Loss on logits).
    Phase B (encoder): freeze the head, run full-graph message passing, optimise
    the ``GNNBackbone`` with Focal Loss; at the end of the local round the
    encoder delta is L2-clipped and noised by the Tier-2 mechanism.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import torch
from torch.utils.data import DataLoader, TensorDataset

from ml.models.dp_engine import TwoTierDPEngine, TwoTierDPConfig
from ml.models.gnn import FocalLoss, FraudGNN


@dataclass
class TrainConfig:
    local_epochs: int = 2
    lr: float = 3e-3
    head_lr: float = 5e-3
    batch_size: int = 512
    focal_alpha: float = 0.75
    focal_gamma: float = 2.0
    family: str = "private_graphsage"
    seed: int = 0


@dataclass
class LocalTrainResult:
    loss: float
    samples: int
    positives: int
    epsilon_spent: float
    encoder_delta_norm: float


def set_seed(seed: int) -> None:
    torch.manual_seed(seed)
    np.random.seed(seed)


def _unwrap(data):
    """Accept either a torch_geometric Data or a BankGraph wrapper."""
    if not hasattr(data, "num_nodes") and hasattr(data, "data"):
        return data.data
    return data


def _masked(data, key: str = "train_mask"):
    data = _unwrap(data)
    mask = data[key] if key in data else torch.ones(data.num_nodes, dtype=torch.bool)
    return mask


def train_local(
    model: FraudGNN,
    data,
    config: TrainConfig,
    dp_engine: TwoTierDPEngine | None = None,
    label_override: np.ndarray | None = None,
) -> LocalTrainResult:
    """Run one local training round (Phase A + Phase B) on one bank's graph."""
    data = _unwrap(data)
    set_seed(config.seed)
    model.train()
    criterion = FocalLoss(alpha=config.focal_alpha, gamma=config.focal_gamma)
    mask = _masked(data)
    y = data.y if label_override is None else torch.tensor(label_override, dtype=torch.long)
    y = y[mask]

    encoder_params = list(model.backbone.parameters())
    head_params = list(model.head.parameters())
    encoder_opt = torch.optim.Adam(encoder_params, lr=config.lr)
    head_opt = torch.optim.Adam(head_params, lr=config.head_lr)

    original_state = dp_engine.snapshot_encoder(model.backbone) if dp_engine is not None else None

    total_loss, steps = 0.0, 0

    # ---- Phase B first: encoder training with Focal Loss (head frozen) ----
    # The head is frozen here so it never receives plain (non-DP) gradients:
    # every head update goes through Tier-1 DP-SGD below.
    for p in head_params:
        p.requires_grad_(False)
    for _ in range(config.local_epochs):
        encoder_opt.zero_grad(set_to_none=True)
        logits = model(data.x, data.edge_index)[mask]
        loss = criterion(logits, y)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(encoder_params, max_norm=1.0)
        encoder_opt.step()
        total_loss += float(loss.detach())
        steps += 1
    for p in head_params:
        p.requires_grad_(True)

    # ---- Phase A: Tier-1 DP-SGD on the classifier head ---------------------
    with torch.no_grad():
        emb = model.backbone(data.x, data.edge_index)[mask]
    emb = emb.detach()
    dataset = TensorDataset(emb, y.float())
    loader = DataLoader(dataset, batch_size=min(config.batch_size, max(1, len(dataset))), shuffle=True)

    head_module, head_opt, head_loader = model.head, head_opt, loader
    if dp_engine is not None and dp_engine.config.enabled:
        head_module, head_opt, head_loader = dp_engine.wrap_head(model.head, head_opt, loader)
    head_criterion = FocalLoss(alpha=config.focal_alpha, gamma=config.focal_gamma)

    for _ in range(config.local_epochs):
        for xb, yb in head_loader:
            head_opt.zero_grad(set_to_none=True)
            logits = head_module(xb)
            loss = head_criterion(logits, yb)
            loss.backward()
            head_opt.step()
            total_loss += float(loss.detach())
            steps += 1
    if dp_engine is not None and dp_engine.config.enabled and head_module is not model.head:
        # unwrap GradSampleModule so the plain head remains for inference
        raw_state = head_module.state_dict()
        clean_state = {
            (k[len("_module."):] if k.startswith("_module.") else k): v
            for k, v in raw_state.items()
        }
        model.head.load_state_dict(clean_state)
        # detach Opacus hooks — otherwise later phases (or later fits on the
        # same model) would fire hooks without matching activations
        head_module.remove_hooks()

    # ---- Tier-2 encoder delta DP ------------------------------------------
    delta_norm = 0.0
    if dp_engine is not None and original_state is not None:
        delta_norm = dp_engine.clip_and_noise_encoder_delta(model.backbone, original_state)

    eps = dp_engine.get_epsilon() if dp_engine is not None else 0.0
    return LocalTrainResult(
        loss=total_loss / max(1, steps),
        samples=int(mask.sum()),
        positives=int(y.sum()),
        epsilon_spent=float(eps),
        encoder_delta_norm=delta_norm,
    )


@torch.no_grad()
def evaluate_local(model: FraudGNN, data) -> dict[str, float]:
    data = _unwrap(data)
    """Per-bank evaluation: loss, accuracy, AUROC (guarded for single-class)."""
    model.eval()
    mask = _masked(data)
    logits = model(data.x, data.edge_index)[mask]
    y = data.y[mask].float()
    probs = torch.sigmoid(logits)
    loss = float(torch.nn.functional.binary_cross_entropy_with_logits(logits, y))
    preds = (probs >= 0.5).long()
    acc = float((preds == data.y[mask]).float().mean())
    auroc = _auroc(y.numpy(), probs.numpy())
    return {"loss": loss, "accuracy": acc, "auroc": auroc, "samples": int(mask.sum())}


@torch.no_grad()
def score_nodes(model: FraudGNN, data, token_list: list[str]) -> dict[str, float]:
    """Return per-account fraud scores for the bank's own accounts."""
    model.eval()
    mask = _masked(data)
    data = _unwrap(data)
    probs = torch.sigmoid(model(data.x, data.edge_index)[mask])
    local_tokens = [t for t, m in zip(token_list, mask.tolist()) if m]
    return {t: float(p) for t, p in zip(local_tokens, probs.tolist())}


def _auroc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score).astype(float)
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return 0.5
    order = np.argsort(y_score)
    ranks = np.empty(len(y_score))
    ranks[order] = np.arange(1, len(y_score) + 1)
    # average ranks for ties
    sorted_scores = y_score[order]
    i = 0
    while i < len(sorted_scores):
        j = i
        while j + 1 < len(sorted_scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        if j > i:
            avg = (i + j + 2) / 2
            ranks[order[i:j + 1]] = avg
        i = j + 1
    sum_pos_ranks = float(ranks[y_true == 1].sum())
    n_pos, n_neg = len(pos), len(neg)
    return float((sum_pos_ranks - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))
