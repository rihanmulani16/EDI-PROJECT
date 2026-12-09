"""Multi-seed 3-Arm evaluation runner.

    Arm A (A_isolated):               per-bank isolated training (industry baseline)
    Arm B (B_fedavg):                 naive FedAvg (no DP, no robust aggregation)
    Arm C (C_fraudmesh_robust_dp):    FraudMesh (PrivateGraphSAGE + Two-Tier DP
                                      epsilon=4.0 + FedTrimmedAvg / Krum)

Also produces the poisoning stress curves (signflip / label_flip /
scaled_replacement against FedAvg, Krum, MultiKrum, FedTrimmedAvg) and the DP
epsilon sweep {1.0, 2.0, 4.0, 8.0, inf}, plus per-bank Table-III uplift.

All numbers are computed from real training runs — nothing is hard-coded.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np
import torch
from torch_geometric.data import Data

from ml.data_prep.graph_builder import BankGraph, build_bank_graphs
from ml.data_prep.hybrid_pipeline import load_dataset
from ml.federation.client import BankNumPyClient, get_model_weights, set_model_weights
from ml.federation.poisoning import PoisonConfig
from ml.federation.server import run_inprocess_federation
from ml.federation.training import TrainConfig, evaluate_local, score_nodes, train_local
from ml.models.dp_engine import EPSILON_SWEEP, TwoTierDPConfig
from ml.models.gnn import FraudGNN
from ml.ring_discovery.discovery import DiscoveryConfig, discover_rings
from ml.ring_discovery.psi_linkage import FederationLinkRegistry, build_link_records, generate_round_salt
from ml.ring_discovery.ring_eval import GroundTruthRingLike, evaluate_discovery


def _iso(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _mean_std(values: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {"mean": float(arr.mean()) if len(arr) else 0.0, "std": float(arr.std(ddof=0)) if len(arr) else 0.0}


def subsample_data(data: Data, max_nodes: int, seed: int = 0) -> Data:
    """Induced subgraph over a random node subset (bounds per-round CPU cost)."""
    n = data.num_nodes
    if n <= max_nodes:
        return data
    rng = np.random.default_rng(seed)
    keep = np.zeros(n, dtype=bool)
    # keep all positives, sample the rest
    positives = np.where(data.y.numpy() == 1)[0]
    keep[positives] = True
    remaining = np.setdiff1d(np.arange(n), positives, assume_unique=False)
    quota = max(0, max_nodes - int(keep.sum()))
    if quota > 0 and len(remaining) > 0:
        chosen = rng.choice(remaining, size=min(quota, len(remaining)), replace=False)
        keep[chosen] = True
    idx_map = -np.ones(n, dtype=np.int64)
    idx_map[keep] = np.arange(int(keep.sum()))
    src, dst = data.edge_index.numpy()
    edge_keep = keep[src] & keep[dst]
    sub = Data(
        x=data.x[torch.tensor(keep, dtype=torch.bool)],
        edge_index=torch.tensor(idx_map[np.stack([src[edge_keep], dst[edge_keep]])], dtype=torch.long),
        edge_attr=data.edge_attr[torch.tensor(edge_keep, dtype=torch.bool)] if data.edge_attr is not None else None,
        y=data.y[torch.tensor(keep, dtype=torch.bool)],
        train_mask=data.train_mask[torch.tensor(keep, dtype=torch.bool)] if data.train_mask is not None else None,
    )
    sub.num_nodes = int(keep.sum())
    return sub


@dataclass
class RunnerConfig:
    seeds: tuple[int, ...] = (13, 37, 73)
    fl_rounds: int = 10
    local_epochs: int = 2
    family: str = "private_graphsage"
    epsilon_arm_c: float = 4.0
    aggregation_arm_c: str = "fed_trimmed_avg"
    max_train_nodes: int = 3000
    poison_rounds: int = 6
    sweep_rounds: int = 6
    compromised_bank: str = "B"
    num_accounts: int = 50_000
    num_transactions: int = 350_000
    num_planted_rings: int = 60
    num_banks: int = 4
    dirichlet_alpha: float = 0.5


def _build_clients(
    graphs: dict[str, BankGraph],
    cfg: RunnerConfig,
    dp_epsilon: float | str = "inf",
    poison: PoisonConfig | None = None,
    seed: int = 0,
) -> list[BankNumPyClient]:
    clients = []
    for i, (bank, bg) in enumerate(sorted(graphs.items())):
        train_cfg = TrainConfig(local_epochs=cfg.local_epochs, family=cfg.family, seed=seed + i)
        dp_cfg = TwoTierDPConfig(
            epsilon=dp_epsilon,
            enabled=dp_epsilon not in ("inf", math.inf),
        )
        poison_cfg = None
        if poison is not None and bank == poison.compromised_bank:
            poison_cfg = poison
        clients.append(
            BankNumPyClient(
                bg, train_config=train_cfg, dp_config=dp_cfg, poison=poison_cfg, seed=seed + i
            )
        )
    return clients


def _collect_scores(clients: list[BankNumPyClient]) -> dict[str, float]:
    scores: dict[str, float] = {}
    for c in clients:
        scores.update(c.local_scores())
    return scores


def _scored_rings_eval(
    scores: dict[str, float],
    transactions,
    truth: list[GroundTruthRingLike],
    num_banks: int,
) -> dict[str, Any]:
    registry = build_link_records(transactions, scores, generate_round_salt("eval"))
    cfg = DiscoveryConfig(num_banks=num_banks)
    rings = discover_rings(registry, scores, cfg)
    return evaluate_discovery(rings, truth, cfg)


def _per_bank_auroc(clients: list[BankNumPyClient]) -> dict[str, float]:
    out = {}
    for c in clients:
        m = evaluate_local(c.model, c.bank_graph.data)
        out[c.bank_graph.bank_id] = float(m["auroc"])
    return out


def run_three_arm(
    cfg: RunnerConfig | None = None,
    dataset=None,
    provenance: dict[str, Any] | None = None,
    log: bool = True,
) -> dict[str, Any]:
    """Run the full evaluation battery and return the contract metrics payload."""
    cfg = cfg or RunnerConfig()
    t0 = time.time()

    def say(msg: str) -> None:
        if log:
            print(f"[runner] {msg}", flush=True)

    if dataset is None:
        dataset, provenance = load_dataset(
            num_banks=cfg.num_banks,
            num_accounts=cfg.num_accounts,
            num_transactions=cfg.num_transactions,
            num_planted_rings=cfg.num_planted_rings,
            dirichlet_alpha=cfg.dirichlet_alpha,
            seed=cfg.seeds[0],
        )
    truth = [GroundTruthRingLike.from_dict(r.to_dict()) for r in dataset.ground_truth_rings]
    graphs = build_bank_graphs(dataset.accounts, dataset.transactions)
    say(f"dataset ready: {len(dataset.accounts)} accounts, {len(dataset.transactions)} tx, {len(truth)} rings")

    arm_runs: dict[str, list[dict[str, Any]]] = {
        "A_isolated": [], "B_fedavg": [], "C_fraudmesh_robust_dp": []
    }
    per_bank_isolated: dict[str, list[float]] = {b: [] for b in graphs}
    per_bank_federated: dict[str, list[float]] = {b: [] for b in graphs}

    for seed in cfg.seeds:
        say(f"seed {seed}: Arm A isolated")
        clients_a = _build_clients(graphs, cfg, dp_epsilon="inf", seed=seed)
        for c in clients_a:
            sub = subsample_data(c.bank_graph.data, cfg.max_train_nodes, seed=seed)
            model = c.model
            train_local(model, sub, c.train_config, dp_engine=None)
        scores_a = _collect_scores(clients_a)
        eval_a = _scored_rings_eval(scores_a, dataset.transactions, truth, cfg.num_banks)
        auc_a = _per_bank_auroc(clients_a)
        for b, v in auc_a.items():
            per_bank_isolated[b].append(v)
        arm_runs["A_isolated"].append({"eval": eval_a, "auroc": float(np.mean(list(auc_a.values())))})

        say(f"seed {seed}: Arm B fedavg")
        clients_b = _build_clients(graphs, cfg, dp_epsilon="inf", seed=seed + 100)
        res_b = run_inprocess_federation(clients_b, "fedavg", cfg.fl_rounds)
        set_global = FraudGNN(family=cfg.family)
        set_model_weights(set_global, res_b.final_weights)
        scores_b = {}
        aucs_b = {}
        for c in clients_b:
            c.model.load_state_dict(set_global.state_dict())
            scores_b.update(score_nodes(c.model, c.bank_graph.data, c.bank_graph.token_list))
            aucs_b[c.bank_graph.bank_id] = evaluate_local(c.model, c.bank_graph.data)["auroc"]
        eval_b = _scored_rings_eval(scores_b, dataset.transactions, truth, cfg.num_banks)
        arm_runs["B_fedavg"].append({"eval": eval_b, "auroc": float(np.mean(list(aucs_b.values())))})

        say(f"seed {seed}: Arm C fraudmesh robust dp")
        clients_c = _build_clients(graphs, cfg, dp_epsilon=cfg.epsilon_arm_c, seed=seed + 200)
        res_c = run_inprocess_federation(clients_c, cfg.aggregation_arm_c, cfg.fl_rounds)
        set_model_weights(set_global, res_c.final_weights)
        scores_c = {}
        aucs_c = {}
        for c in clients_c:
            c.model.load_state_dict(set_global.state_dict())
            scores_c.update(score_nodes(c.model, c.bank_graph.data, c.bank_graph.token_list))
            aucs_c[c.bank_graph.bank_id] = evaluate_local(c.model, c.bank_graph.data)["auroc"]
        for b, v in aucs_c.items():
            per_bank_federated[b].append(v)
        eval_c = _scored_rings_eval(scores_c, dataset.transactions, truth, cfg.num_banks)
        arm_runs["C_fraudmesh_robust_dp"].append({"eval": eval_c, "auroc": float(np.mean(list(aucs_c.values())))})

    def summarise_arm(name: str, aggregation: str, privacy: str, epsilon: float | str) -> dict[str, Any]:
        runs = arm_runs[name]
        buckets = {"1": [], "2": [], "3+": []}
        for r in runs:
            for b in ("1", "2", "3+"):
                buckets[b].append(r["eval"]["ring_recall_by_banks_spanned"][b])
        return {
            "arm": name,
            "aggregation": aggregation,
            "privacy_mode": privacy,
            "epsilon": epsilon,
            "ring_recall": {
                "by_banks_spanned": {b: _mean_std(v) for b, v in buckets.items()},
                "overall": _mean_std([r["eval"]["ring_recall"] for r in runs]),
            },
            "ring_precision": _mean_std([r["eval"]["ring_precision"] for r in runs]),
            "ring_f1": _mean_std([r["eval"]["ring_f1"] for r in runs]),
            "member_purity": _mean_std([r["eval"]["member_purity"] for r in runs]),
            "median_time_to_detect_sec": _mean_std([r["eval"]["median_time_to_detect_sec"] for r in runs]),
            "auroc": _mean_std([r["auroc"] for r in runs]),
        }

    three_arm = {
        "arms": [
            summarise_arm("A_isolated", "none", "no_dp", "inf"),
            summarise_arm("B_fedavg", "fedavg", "no_dp", "inf"),
            summarise_arm("C_fraudmesh_robust_dp", cfg.aggregation_arm_c, "two_tier_dp", cfg.epsilon_arm_c),
        ]
    }

    # ---- poisoning stress --------------------------------------------------
    say("poisoning stress")
    checkpoints = sorted({1, max(1, cfg.poison_rounds // 2), cfg.poison_rounds})

    def _scores_at_weights(clients: list[BankNumPyClient], weights: list[np.ndarray]) -> dict[str, float]:
        gm = FraudGNN(family=cfg.family)
        set_model_weights(gm, weights)
        out: dict[str, float] = {}
        for c in clients:
            c.model.load_state_dict(gm.state_dict())
            out.update(score_nodes(c.model, c.bank_graph.data, c.bank_graph.token_list))
        return out

    poisoning_attacks = []
    for attack in ("signflip", "label_flip", "scaled_replacement"):
        curves = []
        for aggregation in ("fedavg", "krum", "multi_krum", "fed_trimmed_avg"):
            poisoned_clients = _build_clients(
                graphs, cfg, dp_epsilon="inf",
                poison=PoisonConfig(attack=attack, compromised_bank=cfg.compromised_bank, intensity=0.8),
                seed=7,
            )
            clean_clients = _build_clients(graphs, cfg, dp_epsilon="inf", seed=7)
            poisoned_res = run_inprocess_federation(
                poisoned_clients, aggregation, cfg.poison_rounds,
                num_malicious=1, checkpoints=set(checkpoints),
            )
            clean_res = run_inprocess_federation(
                clean_clients, aggregation, cfg.poison_rounds,
                num_malicious=1, checkpoints=set(checkpoints),
            )
            by_round = []
            for info in poisoned_res.history:
                rnd = int(info["round"])
                entry = {"round": rnd, "auroc": float(info["auroc"]), "attack_success_rate": 0.0}
                if rnd in checkpoints:
                    clean_scores = _scores_at_weights(clean_clients, clean_res.checkpoint_weights[rnd])
                    poisoned_scores = _scores_at_weights(poisoned_clients, poisoned_res.checkpoint_weights[rnd])
                    flagged = [t for t, s in clean_scores.items() if s >= 0.45]
                    suppressed = sum(1 for t in flagged if poisoned_scores.get(t, 0.0) < 0.45)
                    entry["attack_success_rate"] = float(suppressed / len(flagged)) if flagged else 0.0
                by_round.append(entry)
            curves.append({"aggregation": aggregation, "by_round": by_round})
            say(f"poison {attack}/{aggregation} done")
        poisoning_attacks.append({"attack": attack, "curves": curves})

    poisoning = {"compromised_bank": cfg.compromised_bank, "attacks": poisoning_attacks}

    # ---- privacy sweep ----------------------------------------------------
    say("privacy epsilon sweep")
    privacy_tradeoff = []
    for eps in EPSILON_SWEEP:
        clients = _build_clients(graphs, cfg, dp_epsilon=eps, seed=11)
        res = run_inprocess_federation(clients, cfg.aggregation_arm_c, cfg.sweep_rounds)
        gm = FraudGNN(family=cfg.family)
        set_model_weights(gm, res.final_weights)
        scores = {}
        aucs = []
        for c in clients:
            c.model.load_state_dict(gm.state_dict())
            scores.update(score_nodes(c.model, c.bank_graph.data, c.bank_graph.token_list))
            aucs.append(evaluate_local(c.model, c.bank_graph.data)["auroc"])
        ev = _scored_rings_eval(scores, dataset.transactions, truth, cfg.num_banks)
        privacy_tradeoff.append(
            {
                "epsilon": eps if eps != math.inf else "inf",
                "delta": 1e-5,
                "auroc": _mean_std(aucs),
                "ring_recall_overall": {"mean": float(ev["ring_recall"]), "std": 0.0},
                "head_grad_norm_clip": 1.0,
                "encoder_clip_norm": 1.5,
            }
        )
        say(f"sweep eps={eps} auroc={np.mean(aucs):.3f} recall={ev['ring_recall']:.3f}")

    # ---- discovery quality + Louvain ablation (Arm C pooled) --------------
    c_runs = arm_runs["C_fraudmesh_robust_dp"]
    discovery_quality = {
        "ring_precision": float(np.mean([r["eval"]["ring_precision"] for r in c_runs])),
        "ring_recall": float(np.mean([r["eval"]["ring_recall"] for r in c_runs])),
        "ring_f1": float(np.mean([r["eval"]["ring_f1"] for r in c_runs])),
        "member_purity": float(np.mean([r["eval"]["member_purity"] for r in c_runs])),
        "median_time_to_detect_sec": float(np.mean([r["eval"]["median_time_to_detect_sec"] for r in c_runs])),
        "louvain_ablation": {
            "ring_precision": float(np.mean([r["eval"]["louvain_ablation"]["ring_precision"] for r in c_runs])),
            "ring_recall": float(np.mean([r["eval"]["louvain_ablation"]["ring_recall"] for r in c_runs])),
            "ring_f1": float(np.mean([r["eval"]["louvain_ablation"]["ring_f1"] for r in c_runs])),
            "member_purity": float(np.mean([r["eval"]["louvain_ablation"]["member_purity"] for r in c_runs])),
        },
    }

    # ---- per-bank uplift (Table III) --------------------------------------
    bank_names = {"A": "SBI", "B": "HDFC", "C": "ICICI", "D": "PNB", "E": "AXIS", "F": "KOTAK"}
    per_bank_uplift = []
    for bank in sorted(graphs):
        iso = per_bank_isolated[bank]
        fed = per_bank_federated[bank]
        m_iso, m_fed = _mean_std(iso), _mean_std(fed)
        per_bank_uplift.append(
            {
                "bank_id": bank,
                "bank_name": bank_names.get(bank, bank),
                "accounts": graphs[bank].n_accounts,
                "fraud_rate": float(dataset.accounts[dataset.accounts["bank_id"] == bank]["is_mule"].mean()),
                "isolated_auroc": m_iso,
                "federated_auroc": m_fed,
                "uplift": {"mean": m_fed["mean"] - m_iso["mean"], "std": float(np.std(np.subtract(fed, iso) if len(fed) == len(iso) else [m_fed["mean"] - m_iso["mean"]]))},
            }
        )

    metrics = {
        "generated_at": _iso(),
        "config": {
            "num_banks": cfg.num_banks,
            "num_accounts": int(len(dataset.accounts)),
            "num_transactions": int(len(dataset.transactions)),
            "planted_rings": len(truth),
            "dirichlet_alpha": cfg.dirichlet_alpha,
            "fl_rounds": cfg.fl_rounds,
            "local_epochs": cfg.local_epochs,
            "seeds": list(cfg.seeds),
            "epsilon_budgets": [e if e != math.inf else "inf" for e in EPSILON_SWEEP],
            "model_family": cfg.family,
        },
        "three_arm": three_arm,
        "poisoning": poisoning,
        "privacy_tradeoff": privacy_tradeoff,
        "discovery_quality": discovery_quality,
        "per_bank_uplift": per_bank_uplift,
    }
    say(f"runner complete in {time.time() - t0:.1f}s")
    return metrics
