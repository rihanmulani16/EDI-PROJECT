"""PyG GNNExplainer wrapper (node_mask_type='attributes', edge_mask_type='object')."""

from __future__ import annotations

from dataclasses import dataclass

import torch
from torch_geometric.explain import Explainer, GNNExplainer
from torch_geometric.explain.config import ModelMode

from ml.models.gnn import FraudGNN


@dataclass
class GNNExplanation:
    node_feature_mask: torch.Tensor   # [num_nodes, 12] attribute importance
    edge_mask: torch.Tensor           # [num_edges] object importance
    target_score: float
    target_node: int


def explain_node(
    model: FraudGNN,
    data,
    node_index: int,
    epochs: int = 60,
    seed: int = 0,
) -> GNNExplanation:
    """Run GNNExplainer for one node's fraud score."""
    torch.manual_seed(seed)
    model.eval()
    explainer = Explainer(
        model=model,
        algorithm=GNNExplainer(epochs=epochs),
        explanation_type="model",
        node_mask_type="attributes",
        edge_mask_type="object",
        model_config=dict(
            mode=ModelMode.binary_classification,
            task_level="node",
            return_type="raw",
        ),
    )
    with torch.no_grad():
        target_score = float(torch.sigmoid(model(data.x, data.edge_index)[node_index]))
    explanation = explainer(
        data.x,
        data.edge_index,
        target=torch.zeros(data.num_nodes, dtype=torch.long),
        index=node_index,
    )
    node_mask = explanation.node_mask
    edge_mask = explanation.edge_mask
    if node_mask is None:
        node_mask = torch.ones(data.num_nodes, data.x.size(1))
    if edge_mask is None:
        edge_mask = torch.ones(data.edge_index.size(1))
    return GNNExplanation(
        node_feature_mask=node_mask.detach(),
        edge_mask=edge_mask.detach(),
        target_score=target_score,
        target_node=node_index,
    )
