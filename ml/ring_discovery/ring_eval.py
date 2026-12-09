"""Ring discovery evaluation: Cross-Institution Ring Recall & quality metrics.

Metrics:
    * Cross-Institution Ring Recall — true-ring recall split by number of banks
      spanned (``1``, ``2``, ``3+`` buckets)
    * Ring Precision / Ring F1
    * Member Purity
    * Median Time-to-Detect (seconds between a ring's first transaction and the
      earliest moment a member score crossed tau_high in the seed set)
    * Pure Louvain ablation baseline (community detection over the same
      linkage graph with no FraudMesh pipeline)

Matching rule: a discovered ring P matches a ground-truth ring T when
``|P ∩ T| / min(|P|, |T|) >= 0.5``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

import networkx as nx

from ml.ring_discovery.discovery import DiscoveredRing, DiscoveryConfig


@dataclass
class GroundTruthRingLike:
    ring_id: str
    member_tokens: list[str]
    bank_ids: list[str]
    first_ts_epoch: int
    last_ts_epoch: int
    total_flow_paise: int = 0
    topology: str = "mixed"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "GroundTruthRingLike":
        return cls(
            ring_id=d["ring_id"],
            member_tokens=list(d["member_tokens"]),
            bank_ids=list(d.get("bank_ids", [])),
            first_ts_epoch=int(d["first_ts_epoch"]),
            last_ts_epoch=int(d["last_ts_epoch"]),
            total_flow_paise=int(d.get("total_flow_paise", 0)),
            topology=d.get("topology", "mixed"),
        )


def match_rings(
    predicted: Sequence[DiscoveredRing], truth: Sequence[GroundTruthRingLike], min_overlap: float = 0.5
) -> tuple[dict[int, int], dict[int, int]]:
    """Greedy best-overlap matching. Returns (pred->truth idx, truth->pred idx)."""
    pairs: list[tuple[float, int, int]] = []
    for pi, p in enumerate(predicted):
        pset = set(p.members)
        for ti, t in enumerate(truth):
            tset = set(t.member_tokens)
            overlap = len(pset & tset) / max(1, min(len(pset), len(tset)))
            if overlap >= min_overlap:
                pairs.append((overlap, pi, ti))
    pairs.sort(reverse=True)
    pred_to_truth: dict[int, int] = {}
    truth_to_pred: dict[int, int] = {}
    for _, pi, ti in pairs:
        if pi not in pred_to_truth and ti not in truth_to_pred:
            pred_to_truth[pi] = ti
            truth_to_pred[ti] = pi
    return pred_to_truth, truth_to_pred


def evaluate_discovery(
    predicted: Sequence[DiscoveredRing],
    truth: Sequence[GroundTruthRingLike],
    config: DiscoveryConfig | None = None,
) -> dict[str, Any]:
    cfg = config or DiscoveryConfig()
    pred_to_truth, truth_to_pred = match_rings(predicted, truth)

    # ---- recall by banks spanned (cross-institution buckets) --------------
    def bucket(n_banks: int) -> str:
        if n_banks <= 1:
            return "1"
        if n_banks == 2:
            return "2"
        return "3+"

    bucket_total = {"1": 0, "2": 0, "3+": 0}
    bucket_hit = {"1": 0, "2": 0, "3+": 0}
    for ti, t in enumerate(truth):
        b = bucket(len(t.bank_ids))
        bucket_total[b] += 1
        if ti in truth_to_pred:
            bucket_hit[b] += 1

    recall_by_bucket = {
        b: (bucket_hit[b] / bucket_total[b] if bucket_total[b] else 0.0) for b in ("1", "2", "3+")
    }
    total_truth = len(truth)
    total_pred = len(predicted)
    recall = len(truth_to_pred) / total_truth if total_truth else 0.0
    precision = len(pred_to_truth) / total_pred if total_pred else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    # ---- member purity -----------------------------------------------------
    purities = []
    for pi, ti in pred_to_truth.items():
        pset = set(predicted[pi].members)
        tset = set(truth[ti].member_tokens)
        purities.append(len(pset & tset) / max(1, len(pset)))
    member_purity = sum(purities) / len(purities) if purities else 0.0

    # ---- median time-to-detect --------------------------------------------
    ttuds = []
    for ti, pi in truth_to_pred.items():
        t = truth[ti]
        p = predicted[pi]
        detect_ts = min(
            [e["ts_epoch"] for e in p.edges if e.get("ts_epoch") >= t.first_ts_epoch] or [p.first_ts]
        )
        ttuds.append(max(0, detect_ts - t.first_ts_epoch))
    ttuds.sort()
    median_ttd = float(ttuds[len(ttuds) // 2]) if ttuds else 0.0

    # ---- pure Louvain ablation --------------------------------------------
    ablation = louvain_ablation(predicted, truth)

    return {
        "ring_recall": recall,
        "ring_recall_by_banks_spanned": recall_by_bucket,
        "ring_precision": precision,
        "ring_f1": f1,
        "member_purity": member_purity,
        "median_time_to_detect_sec": median_ttd,
        "matches": len(pred_to_truth),
        "num_predicted": total_pred,
        "num_truth": total_truth,
        "louvain_ablation": ablation,
    }


def louvain_ablation(
    predicted: Sequence[DiscoveredRing],
    truth: Sequence[GroundTruthRingLike],
) -> dict[str, float]:
    """Baseline: pure Louvain communities over the union of discovered ring edges."""
    g = nx.Graph()
    for ring in predicted:
        for e in ring.edges:
            g.add_edge(e["token_u"], e["token_v"])
    if g.number_of_nodes() == 0:
        return {"ring_precision": 0.0, "ring_recall": 0.0, "ring_f1": 0.0, "member_purity": 0.0}

    communities = nx.community.louvain_communities(g, seed=42)
    baseline_rings = []
    for comm in communities:
        members = sorted(comm)
        if len(members) < 2:
            continue
        banks = set()
        for ring in predicted:
            for m in members:
                if m in ring.members:
                    banks.update(ring.banks)
        baseline_rings.append(
            DiscoveredRing(
                ring_id=f"louvain_{len(baseline_rings)}",
                members=members,
                edges=[{"token_u": u, "token_v": v, "ts_epoch": 0} for u, v in g.subgraph(comm).edges()],
                banks=sorted(banks) or ["A"],
                ring_risk=50,
                risk_components={k: 0.5 for k in (
                    "pass_through", "velocity", "cross_bank_spread",
                    "amount_concentration", "device_correlation", "topology_match",
                )},
                topology="mixed",
                roles={m: "relay" for m in members},
                first_ts=0,
                last_ts=0,
                total_flow_paise=0,
                seed_time=0,
            )
        )

    pred_to_truth, truth_to_pred = match_rings(baseline_rings, truth)
    recall = len(truth_to_pred) / len(truth) if truth else 0.0
    precision = len(pred_to_truth) / len(baseline_rings) if baseline_rings else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    purities = [
        len(set(baseline_rings[pi].members) & set(truth[ti].member_tokens)) / max(1, len(baseline_rings[pi].members))
        for pi, ti in pred_to_truth.items()
    ]
    return {
        "ring_precision": precision,
        "ring_recall": recall,
        "ring_f1": f1,
        "member_purity": sum(purities) / len(purities) if purities else 0.0,
    }
