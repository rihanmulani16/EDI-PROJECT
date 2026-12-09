"""Flower NumPyClient for one bank's local graph."""

from __future__ import annotations

import numpy as np
import torch
from flwr.client import NumPyClient

from ml.data_prep.graph_builder import BankGraph
from ml.federation.poisoning import PoisonConfig, apply_attack_to_weights, apply_label_flip
from ml.federation.training import TrainConfig, evaluate_local, score_nodes, train_local
from ml.models.dp_engine import TwoTierDPEngine, TwoTierDPConfig
from ml.models.gnn import FraudGNN


def get_model_weights(model: torch.nn.Module) -> list[np.ndarray]:
    return [p.detach().cpu().numpy().copy() for p in model.state_dict().values()]


def set_model_weights(model: torch.nn.Module, weights: list[np.ndarray]) -> None:
    state = model.state_dict()
    new_state = {k: torch.tensor(w) for k, w in zip(state.keys(), weights)}
    model.load_state_dict(new_state, strict=True)


class BankNumPyClient(NumPyClient):
    """Local trainer for one bank. Optionally compromised (poisoning simulator)."""

    def __init__(
        self,
        bank_graph: BankGraph,
        train_config: TrainConfig | None = None,
        dp_config: TwoTierDPConfig | None = None,
        poison: PoisonConfig | None = None,
        seed: int = 0,
    ):
        self.bank_graph = bank_graph
        self.train_config = train_config or TrainConfig(seed=seed)
        self.dp_config = dp_config or TwoTierDPConfig(enabled=False, epsilon="inf")
        self.poison = poison
        self.seed = seed
        self.model = FraudGNN(family=self.train_config.family)
        self.rng = np.random.default_rng(seed)

    def get_parameters(self, config: dict | None = None) -> list[np.ndarray]:
        return get_model_weights(self.model)

    def set_parameters(self, parameters: list[np.ndarray]) -> None:
        set_model_weights(self.model, parameters)

    def fit(self, parameters, config):
        self.set_parameters(parameters)
        global_weights = [w.copy() for w in parameters]

        label_override = None
        if self.poison is not None and self.poison.attack == "label_flip" and self.poison.intensity > 0:
            label_override = apply_label_flip(
                self.bank_graph.data.y.numpy(), self.poison.intensity, self.rng
            )

        dp_engine = TwoTierDPEngine(config=self.dp_config)
        result = train_local(
            self.model,
            self.bank_graph.data,
            self.train_config,
            dp_engine=dp_engine,
            label_override=label_override,
        )

        local_weights = get_model_weights(self.model)
        if self.poison is not None and self.poison.attack in ("signflip", "scaled_replacement") and self.poison.intensity > 0:
            local_weights = apply_attack_to_weights(
                global_weights, local_weights, self.poison, self.rng
            )
            set_model_weights(self.model, local_weights)

        metrics = {
            "train_loss": float(result.loss),
            "bank_id": self.bank_graph.bank_id,
            "epsilon_spent": float(result.epsilon_spent),
            "encoder_delta_norm": float(result.encoder_delta_norm),
            "positives": int(result.positives),
        }
        return local_weights, int(result.samples), metrics

    def evaluate(self, parameters, config):
        self.set_parameters(parameters)
        metrics = evaluate_local(self.model, self.bank_graph.data)
        return float(metrics["loss"]), int(metrics["samples"]), {
            "auroc": float(metrics["auroc"]),
            "accuracy": float(metrics["accuracy"]),
            "bank_id": self.bank_graph.bank_id,
        }

    def local_scores(self) -> dict[str, float]:
        return score_nodes(self.model, self.bank_graph, self.bank_graph.token_list)
