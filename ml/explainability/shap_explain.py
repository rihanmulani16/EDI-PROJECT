"""SHAP explanations for FraudMesh predictions.

Two complementary views:
    * ``shap_node_features`` — SHAP over the 12 engineered node features by
      mean-imputing feature subsets and running the full GNN (graph fixed).
      This aligns 1:1 with the contract ``shap_attribution`` schema.
    * ``shap_head_embedding`` — SHAP over the 64-dim classifier-head embedding
      (the DP-trained ``MLPClassifierHead`` isolated), giving the head-level
      attribution strength used by the reason mapper.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch

from ml.data_prep.graph_builder import NODE_FEATURE_NAMES
from ml.models.gnn import FraudGNN


@dataclass
class ShapResult:
    feature_names: list[str]
    feature_values: list[float]
    shap_values: list[float]
    base_value: float
    head_shap_abs_mean: float


def shap_node_features(
    model: FraudGNN,
    data,
    node_index: int,
    background_size: int = 8,
    seed: int = 0,
) -> ShapResult:
    """KernelSHAP over the 12 node features of the target node."""
    import shap

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model.eval()
    x = data.x.clone()
    baseline = x.mean(dim=0)
    target_row = x[node_index].clone()

    def f(masked_rows: np.ndarray) -> np.ndarray:
        """masked_rows: [B, 12] — feature subsets (1=preserved, 0=imputed)."""
        outs = []
        with torch.no_grad():
            for row in masked_rows:
                x_mod = x.clone()
                keep = torch.tensor(row, dtype=torch.float32)
                x_mod[node_index] = target_row * keep + baseline * (1 - keep)
                out = torch.sigmoid(model(x_mod, data.edge_index)[node_index])
                outs.append(float(out))
        return np.asarray(outs)

    masker = shap.maskers.Independent(np.ones((1, 12), dtype=np.float32), max_samples=background_size)
    explainer = shap.PermutationExplainer(f, masker, seed=seed)
    explanation = explainer(np.ones((1, 12), dtype=np.float32), max_evals=96)
    shap_vals = np.asarray(explanation.values[0], dtype=float).reshape(-1)[:12]

    # head-level attribution strength (embedding view)
    with torch.no_grad():
        emb = model.backbone(data.x, data.edge_index)[node_index]
        base = float(torch.sigmoid(model.head(emb.unsqueeze(0))))
        pert = emb.unsqueeze(0).repeat(64, 1)
        for d in range(64):
            pert[d, d] = 0.0
        vals = torch.sigmoid(model.head(pert)).cpu().numpy()
        head_abs = float(np.abs(vals - base).mean())

    return ShapResult(
        feature_names=list(NODE_FEATURE_NAMES),
        feature_values=[float(v) for v in target_row.tolist()],
        shap_values=[float(v) for v in shap_vals],
        base_value=float(explanation.base_values[0]) if hasattr(explanation, "base_values") and len(explanation.base_values) else base,
        head_shap_abs_mean=head_abs,
    )
