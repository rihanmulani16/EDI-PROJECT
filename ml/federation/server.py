"""Flower server wiring: FedAvg, Krum/MultiKrum, FedTrimmedAvg + transports.

Two transports:
    * ``inprocess`` — deterministic in-process round loop that calls the real
      flwr ``Strategy.aggregate_fit`` implementations (fast, used by the
      multi-seed runner and poisoning sweeps);
    * ``grpc`` — a real Flower federation: ``flwr.server.start_server`` plus one
      ``start_numpy_client`` thread per bank over gRPC (used by the integration
      test to prove the production wiring).
"""

from __future__ import annotations

import multiprocessing
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
from flwr.common import Code, FitRes, Parameters, Status, ndarrays_to_parameters, parameters_to_ndarrays
from flwr.server.client_manager import ClientManager
from flwr.server.client_proxy import ClientProxy
from flwr.server.strategy import FedAvg, FedTrimmedAvg, Krum
from flwr.server.strategy import Strategy as FlowerStrategy

from ml.federation.client import BankNumPyClient, get_model_weights, set_model_weights
from ml.federation.training import TrainConfig, evaluate_local
from ml.models.dp_engine import TwoTierDPConfig
from ml.models.gnn import FraudGNN

AGGREGATIONS = ("fedavg", "krum", "multi_krum", "fed_trimmed_avg")


class _DummyClientProxy(ClientProxy):
    """Minimal ClientProxy for in-process aggregation."""

    def __init__(self, cid: str):
        super().__init__(cid)

    def get_properties(self, config, timeout=None):  # pragma: no cover - unused
        raise NotImplementedError

    def get_parameters(self, config, timeout=None):  # pragma: no cover - unused
        raise NotImplementedError

    def fit(self, parameters, config, timeout=None, group_id=None):  # pragma: no cover
        raise NotImplementedError

    def evaluate(self, parameters, config, timeout=None, group_id=None):  # pragma: no cover
        raise NotImplementedError

    def reconnect(self, parameters, config, timeout=None, group_id=None):  # pragma: no cover
        raise NotImplementedError


def build_strategy(
    aggregation: str,
    num_clients: int,
    num_malicious: int = 1,
    trimmed_beta: float = 0.2,
    initial_parameters: Parameters | None = None,
    evaluate_fn: Callable | None = None,
) -> FlowerStrategy:
    """Construct the flwr strategy for an aggregation name (contract enum)."""
    if aggregation not in AGGREGATIONS:
        raise ValueError(f"unknown aggregation: {aggregation}")
    common = dict(
        fraction_fit=1.0,
        fraction_evaluate=1.0,
        min_fit_clients=num_clients,
        min_evaluate_clients=num_clients,
        min_available_clients=num_clients,
        initial_parameters=initial_parameters,
        evaluate_fn=evaluate_fn,
    )
    if aggregation == "fedavg":
        return FedAvg(**common)
    if aggregation == "krum":
        return Krum(num_malicious_clients=num_malicious, **common)
    if aggregation == "multi_krum":
        # flwr's Krum implements Multi-Krum through num_clients_to_keep
        return Krum(num_malicious_clients=num_malicious, num_clients_to_keep=max(1, num_clients - num_malicious - 1), **common)
    if aggregation == "fed_trimmed_avg":
        return FedTrimmedAvg(beta=trimmed_beta, **common)
    raise AssertionError


@dataclass
class FederationResult:
    history: list[dict[str, Any]] = field(default_factory=list)
    final_weights: list[np.ndarray] | None = None
    checkpoint_weights: dict[int, list[np.ndarray]] = field(default_factory=dict)
    aggregation: str = ""
    rounds: int = 0


def run_inprocess_federation(
    clients: list[BankNumPyClient],
    aggregation: str,
    num_rounds: int,
    trimmed_beta: float = 0.2,
    num_malicious: int = 1,
    checkpoints: set[int] | None = None,
    on_round: Callable[[int, dict[str, Any]], None] | None = None,
) -> FederationResult:
    """Run federated rounds in-process using the real flwr strategies."""
    model = FraudGNN(family=clients[0].train_config.family)
    weights = get_model_weights(model)
    init_params = ndarrays_to_parameters(weights)
    strategy = build_strategy(
        aggregation,
        num_clients=len(clients),
        num_malicious=num_malicious,
        trimmed_beta=trimmed_beta,
        initial_parameters=init_params,
    )

    history: list[dict[str, Any]] = []
    checkpoints = checkpoints or set()
    checkpoint_weights: dict[int, list[np.ndarray]] = {}
    for rnd in range(1, num_rounds + 1):
        fit_results = []
        for i, client in enumerate(clients):
            w, n, metrics = client.fit(parameters_to_ndarrays(init_params), {})
            res = FitRes(
                status=Status(code=Code.OK, message=""),
                parameters=ndarrays_to_parameters(w),
                num_examples=int(n),
                metrics=metrics,
            )
            fit_results.append((_DummyClientProxy(str(i)), res))

        aggregated = strategy.aggregate_fit(rnd, fit_results, [])
        if aggregated is None or aggregated[0] is None:
            raise RuntimeError(f"aggregation failed in round {rnd}")
        params, agg_metrics = aggregated
        init_params = params
        if rnd in checkpoints:
            checkpoint_weights[rnd] = [w.copy() for w in parameters_to_ndarrays(params)]

        # per-client evaluation with the aggregated model
        eval_metrics = []
        new_weights = parameters_to_ndarrays(params)
        for client in clients:
            client.set_parameters(new_weights)
            m = evaluate_local(client.model, client.bank_graph.data)
            eval_metrics.append(m)
        mean_auroc = float(np.mean([m["auroc"] for m in eval_metrics]))
        mean_loss = float(np.mean([m["loss"] for m in eval_metrics]))
        round_info = {
            "round": rnd,
            "auroc": mean_auroc,
            "loss": mean_loss,
            "per_bank": {c.bank_graph.bank_id: m for c, m in zip(clients, eval_metrics)},
        }
        history.append(round_info)
        if on_round is not None:
            on_round(rnd, round_info)

    return FederationResult(
        history=history,
        final_weights=parameters_to_ndarrays(init_params),
        checkpoint_weights=checkpoint_weights,
        aggregation=aggregation,
        rounds=num_rounds,
    )


def run_flower_grpc_federation(
    clients: list[BankNumPyClient],
    aggregation: str,
    num_rounds: int,
    server_address: str = "127.0.0.1:8080",
) -> Any:
    """Real Flower federation over gRPC: server thread + one client thread per bank."""
    from flwr.client import start_numpy_client
    from flwr.server import ServerConfig, start_server

    model = FraudGNN(family=clients[0].train_config.family)
    init_params = ndarrays_to_parameters(get_model_weights(model))
    strategy = build_strategy(
        aggregation,
        num_clients=len(clients),
        initial_parameters=init_params,
        evaluate_fn=None,
    )

    server_ready = threading.Event()
    server_result: dict[str, Any] = {}

    def _run_server() -> None:
        server_ready.set()
        server_result["history"] = start_server(
            server_address=server_address,
            config=ServerConfig(num_rounds=num_rounds),
            strategy=strategy,
        )

    server_thread = threading.Thread(target=_run_server, daemon=True)
    server_thread.start()
    server_ready.wait(timeout=5)
    time.sleep(1.0)  # allow gRPC socket to bind

    client_threads = []
    for client in clients:
        t = threading.Thread(
            target=lambda c=client: start_numpy_client(
                server_address=server_address, client=c
            ),
            daemon=True,
        )
        client_threads.append(t)
        t.start()

    for t in client_threads:
        t.join(timeout=300)
    server_thread.join(timeout=300)
    return server_result.get("history")
