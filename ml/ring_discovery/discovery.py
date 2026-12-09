"""Deterministic 8-step cross-institution ring discovery.

Parameters (frozen):
    tau_high=0.80, tau_low=0.45, W=24h, delta_max=1800s, k_hops=2,
    min_size=3, flow_floor_paise=1_000_000

Steps:
    1. Seeds: accounts with global score ``s >= tau_high``.
    2. Time-respecting ``k=2`` BFS (``t_out > t_in``, admit nodes with
       ``s >= tau_low``).
    3. Mule-like edge filter: pass-through (forwarding ratio 0.85-1.05 and
       dwell <= delta_max) OR cross-bank shared device hash.
    4. Weakly connected components (components > 25 nodes are subdivided with
       Louvain communities).
    5. Prune components with < min_size nodes or total flow below
       ``flow_floor_paise``.
    6. Role tagging: entry / relay / branch / cash_out.
    7. Parametric ``ring_risk`` in [0,100] with all six ``risk_components``
       exposed.
    8. Rank cross-institution rings (``banks_spanned >= 2``) first, then by
       ring_risk desc.
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import networkx as nx
import numpy as np

from ml.ring_discovery.psi_linkage import FederationLinkRegistry

TAU_HIGH = 0.80
TAU_LOW = 0.45
WINDOW_SEC = 86_400
DELTA_MAX_SEC = 1800
K_HOPS = 2
MIN_SIZE = 3
FLOW_FLOOR_PAISE = 1_000_000

RISK_WEIGHTS = {
    "pass_through": 0.25,
    "velocity": 0.20,
    "cross_bank_spread": 0.20,
    "amount_concentration": 0.15,
    "device_correlation": 0.10,
    "topology_match": 0.10,
}


@dataclass
class DiscoveryConfig:
    tau_high: float = TAU_HIGH
    tau_low: float = TAU_LOW
    window_sec: int = WINDOW_SEC
    delta_max_sec: int = DELTA_MAX_SEC
    k_hops: int = K_HOPS
    min_size: int = MIN_SIZE
    flow_floor_paise: int = FLOW_FLOOR_PAISE
    num_banks: int = 4
    subdivision_size: int = 25


def _iso(ts_epoch: int) -> str:
    return datetime.fromtimestamp(int(ts_epoch), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bucket_to_paise(bucket: str) -> int:
    return {
        "b0_lt_1k": 50_000,
        "b1_1k_10k": 500_000,
        "b2_10k_1l": 5_000_000,
        "b3_1l_10l": 50_000_000,
        "b4_gt_10l": 200_000_000,
    }.get(bucket, 0)


def _risk_band(ring_risk: int) -> str:
    if ring_risk >= 80:
        return "critical"
    if ring_risk >= 60:
        return "high"
    if ring_risk >= 40:
        return "medium"
    return "low"


def _annotate_flow_dynamics(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive per-edge dwell_sec and forwarding_ratio from the registry stream.

    The Federation Ring Registry carries only coarse ``amount_bucket`` and
    ``ts_epoch`` — so the mule-like edge filter computes pass-through evidence
    from exactly what privacy allows: for each sender u, the dwell time since
    u's most recent inbound credit and the ratio between the outgoing bucket
    midpoint and that inbound bucket midpoint. Edges that already carry
    ``forwarding_ratio``/``dwell_sec`` (e.g. evaluator-injected rings) pass
    through unchanged.
    """
    inflows: dict[str, list[tuple[int, int]]] = defaultdict(list)
    totals_in: dict[str, int] = defaultdict(int)
    totals_out: dict[str, int] = defaultdict(int)
    for r in records:
        amt = _bucket_to_paise(r.get("amount_bucket", "b0_lt_1k"))
        totals_out[r["token_u"]] += amt
        totals_in[r["token_v"]] += amt
        if "forwarding_ratio" in r and "dwell_sec" in r:
            continue
        inflows[r["token_v"]].append((int(r["ts_epoch"]), amt))
    for lst in inflows.values():
        lst.sort()

    cursor: dict[str, int] = {}
    for r in records:
        u, ts = r["token_u"], int(r["ts_epoch"])
        out_amt = _bucket_to_paise(r.get("amount_bucket", "b0_lt_1k"))
        # account-level pass-through ratio (aggregate out / aggregate in at u)
        in_total = totals_in.get(u, 0)
        r["sender_flow_ratio"] = (
            float(totals_out.get(u, 0) / in_total) if in_total > 0 else None
        )
        if "forwarding_ratio" in r and "dwell_sec" in r:
            continue
        lst = inflows.get(u, [])
        j = bisect.bisect_right(lst, (ts, float("inf")), lo=cursor.get(u, 0)) - 1
        cursor[u] = max(cursor.get(u, 0), j + 1)
        if j >= 0:
            in_ts, in_amt = lst[j]
            r["dwell_sec"] = float(ts - in_ts)
            r["forwarding_ratio"] = float(out_amt / max(1, in_amt))
        else:
            r["dwell_sec"] = None
            r["forwarding_ratio"] = None
    return records


def _topology_match(edges: list[tuple[str, str]], members: list[str]) -> tuple[str, float]:
    """Classify topology and score similarity to known mule templates."""
    n = len(members)
    out_deg = defaultdict(int)
    in_deg = defaultdict(int)
    for u, v in edges:
        out_deg[u] += 1
        in_deg[v] += 1
    max_out = max(out_deg.values(), default=0)
    max_in = max(in_deg.values(), default=0)
    starts = [m for m in members if in_deg[m] == 0]
    ends = [m for m in members if out_deg[m] == 0]
    closed = not starts and not ends

    if closed and n >= 3:
        return "cycle", 0.9
    if max_out >= 3 and max_in <= 1:
        return "fan_out", 0.85
    if max_in >= 3 and max_out <= 1:
        return "fan_in", 0.85
    if max_out >= 2 and max_in >= 2:
        mid = [m for m in members if in_deg[m] >= 1 and out_deg[m] >= 1]
        if len(mid) == 1:
            return "gather_scatter", 0.8
        return "scatter_gather", 0.75
    if len(starts) == 1 and len(ends) == 1 and max_out <= 2:
        return "chain", 0.8
    return "mixed", 0.45


@dataclass
class DiscoveredRing:
    ring_id: str
    members: list[str]
    edges: list[dict[str, Any]]
    banks: list[str]
    ring_risk: int
    risk_components: dict[str, float]
    topology: str
    roles: dict[str, str]
    first_ts: int
    last_ts: int
    total_flow_paise: int
    seed_time: int
    device_groups: list[list[str]] = field(default_factory=list)

    def summary(self, bank_names: dict[str, str] | None = None) -> str:
        flow_lakh = self.total_flow_paise / 100 / 100_000
        span = max(1, self.last_ts - self.first_ts)
        return (
            f"{len(self.members)}-account {self.topology.replace('_', '-')} across "
            f"{len(self.banks)} bank(s) moved Rs.{flow_lakh:.2f}L in "
            f"{span // 60} minutes with {self.risk_components['pass_through']:.0%} pass-through."
        )


def discover_rings(
    registry: FederationLinkRegistry,
    scores: dict[str, float],
    config: DiscoveryConfig | None = None,
) -> list[DiscoveredRing]:
    """Run the deterministic 8-step discovery pipeline over the link registry."""
    cfg = config or DiscoveryConfig()
    records = _annotate_flow_dynamics([dict(r) for r in registry.records()])

    # --- build directed temporal multigraph --------------------------------
    g = nx.MultiDiGraph()
    for r in records:
        u, v = r["token_u"], r["token_v"]
        g.add_node(u, bank=r["bank_u"], score=scores.get(u, r["local_risk_u"]))
        g.add_node(v, bank=r["bank_v"], score=scores.get(v, r["local_risk_v"]))
        g.add_edge(u, v, **r)

    # ---- Step 1: seeds s >= tau_high --------------------------------------
    seeds = [n for n, d in g.nodes(data=True) if d.get("score", 0.0) >= cfg.tau_high]

    # ---- Step 2: time-respecting k-hop BFS --------------------------------
    admitted: set[str] = set(seeds)
    # edge-wise time-respecting expansion
    adjacency: dict[str, list[tuple[str, int, int]]] = defaultdict(list)  # u -> (v, ts, edge_idx)
    edge_list: list[dict[str, Any]] = []
    for u, v, data in g.edges(data=True):
        ts = int(data["ts_epoch"])
        idx = len(edge_list)
        edge_list.append(dict(data))
        adjacency[u].append((v, ts, idx))
    for lst in adjacency.values():
        lst.sort(key=lambda t: t[1])

    visited_depth: dict[str, int] = {s: 0 for s in seeds}
    queue: deque[tuple[str, int, int]] = deque((s, 0, -math.inf) for s in seeds)
    while queue:
        node, depth, last_ts = queue.popleft()
        if depth >= cfg.k_hops:
            continue
        for (v, ts, idx) in adjacency.get(node, []):
            if ts <= last_ts:
                continue
            if ts - last_ts > cfg.window_sec and last_ts > -math.inf:
                continue
            v_score = g.nodes[v].get("score", 0.0)
            if v_score < cfg.tau_low:
                continue
            if v not in visited_depth or visited_depth[v] > depth + 1:
                visited_depth[v] = depth + 1
                admitted.add(v)
                queue.append((v, depth + 1, ts))

    # ---- Step 3: mule-like edge filter ------------------------------------
    def is_mule_edge(data: dict[str, Any]) -> bool:
        fr = data.get("forwarding_ratio")
        sfr = data.get("sender_flow_ratio")
        dwell = data.get("dwell_sec")
        edge_pt = fr is not None and 0.85 <= fr <= 1.05
        acct_pt = sfr is not None and 0.85 <= sfr <= 1.05
        dwell_ok = dwell is not None and dwell <= cfg.delta_max_sec
        pass_through = (edge_pt or acct_pt) and dwell_ok
        shared_device = bool(data.get("is_cross_bank") and data.get("hashed_device_id"))
        return bool(pass_through or shared_device)

    filtered_edges = []
    for e in edge_list:
        if e["token_u"] in admitted and e["token_v"] in admitted and is_mule_edge(e):
            filtered_edges.append(e)

    # build the filtered graph (in-distribution subgraph)
    fg = nx.DiGraph()
    for e in filtered_edges:
        fg.add_edge(e["token_u"], e["token_v"], **e)
    for n in admitted:
        if n in g.nodes:
            fg.add_node(n, **g.nodes[n])

    # ---- Step 4: weakly components (+ Louvain subdivision) ---------------
    components: list[list[str]] = []
    for comp in nx.weakly_connected_components(fg):
        comp = sorted(comp)
        if len(comp) > cfg.subdivision_size:
            und = fg.subgraph(comp).to_undirected()
            communities = nx.community.louvain_communities(und, seed=42)
            components.extend(sorted(c) for c in communities)
        else:
            components.append(comp)

    # ---- Step 5: prune ----------------------------------------------------
    kept = []
    for comp in components:
        if len(comp) < cfg.min_size:
            continue
        sub = fg.subgraph(comp)
        total_flow = sum(_bucket_to_paise(d.get("amount_bucket", "b0_lt_1k")) for _, _, d in sub.edges(data=True))
        if total_flow < cfg.flow_floor_paise:
            continue
        kept.append((comp, sub, total_flow))

    # ---- Step 6 + 7: roles and risk components ---------------------------
    rings: list[DiscoveredRing] = []
    for rank_idx, (comp, sub, total_flow) in enumerate(kept):
        members = sorted(comp)
        edges = []
        in_deg = defaultdict(int)
        out_deg = defaultdict(int)
        for u, v, d in sub.edges(data=True):
            edges.append(dict(d))
            out_deg[u] += 1
            in_deg[v] += 1
        banks = sorted({g.nodes[m].get("bank", "A") for m in members})
        first_ts = min(int(e["ts_epoch"]) for e in edges)
        last_ts = max(int(e["ts_epoch"]) for e in edges)

        # roles
        roles: dict[str, str] = {}
        for m in members:
            if out_deg[m] == 0:
                roles[m] = "cash_out"
            elif in_deg[m] == 0:
                roles[m] = "entry"
            elif out_deg[m] >= 2:
                roles[m] = "branch"
            else:
                roles[m] = "relay"
        # ensure at least one entry for pure cycles: earliest member becomes entry
        if all(r != "entry" for r in roles.values()):
            earliest = min(edges, key=lambda e: e["ts_epoch"])
            roles[earliest["token_u"]] = "entry"
            if roles.get(earliest["token_u"]) == "cash_out" and out_deg[earliest["token_u"]] > 0:
                roles[earliest["token_u"]] = "entry"

        # risk components
        pt_flags = []
        for e in edges:
            fr = e.get("forwarding_ratio")
            dwell = e.get("dwell_sec")
            if fr is not None and 0.85 <= fr <= 1.05 and (dwell is None or dwell <= cfg.delta_max_sec):
                pt_flags.append(1.0)
            else:
                pt_flags.append(0.0)
        pass_through = float(np.mean(pt_flags)) if pt_flags else 0.0

        span_h = max(1.0, (last_ts - first_ts) / 3600.0)
        velocity = float(min(1.0, len(edges) / max(1.0, len(members)) / max(1.0, span_h) * 2.0))
        cross_bank_spread = float(min(1.0, len(banks) / max(2, cfg.num_banks)))
        amounts = sorted((_bucket_to_paise(e.get("amount_bucket", "b0_lt_1k")) for e in edges), reverse=True)
        top_share = float(sum(amounts[: max(1, len(amounts) // 5)]) / max(1, sum(amounts)))
        round_share = float(np.mean([1.0 if e.get("amount_bucket") in ("b2_10k_1l", "b3_1l_10l", "b4_gt_10l") else 0.0 for e in edges]))
        amount_concentration = float(0.5 * top_share + 0.5 * round_share)

        device_groups: dict[str, set[str]] = defaultdict(set)
        for e in edges:
            if e.get("hashed_device_id"):
                device_groups[e["hashed_device_id"]].add(e["token_u"])
                device_groups[e["hashed_device_id"]].add(e["token_v"])
        cross_dev = 0
        for dev, toks in device_groups.items():
            banks_of_dev = {g.nodes[t].get("bank") for t in toks if t in g.nodes}
            if len(banks_of_dev) >= 2:
                cross_dev += 1
        device_correlation = float(min(1.0, cross_dev / max(1, len(device_groups)))) if device_groups else 0.0

        topology, topo_score = _topology_match(
            [(e["token_u"], e["token_v"]) for e in edges], members
        )

        components_vals = {
            "pass_through": round(pass_through, 4),
            "velocity": round(velocity, 4),
            "cross_bank_spread": round(cross_bank_spread, 4),
            "amount_concentration": round(amount_concentration, 4),
            "device_correlation": round(device_correlation, 4),
            "topology_match": round(topo_score, 4),
        }
        ring_risk = int(round(100 * sum(RISK_WEIGHTS[k] * components_vals[k] for k in RISK_WEIGHTS)))

        seed_time = min(
            (int(e["ts_epoch"]) for e in edges if scores.get(e["token_u"], 0) >= cfg.tau_high),
            default=first_ts,
        )

        rings.append(
            DiscoveredRing(
                ring_id="",
                members=members,
                edges=edges,
                banks=banks,
                ring_risk=max(0, min(100, ring_risk)),
                risk_components=components_vals,
                topology=topology,
                roles=roles,
                first_ts=first_ts,
                last_ts=last_ts,
                total_flow_paise=int(sum(amounts)),
                seed_time=seed_time,
                device_groups=[sorted(t) for t in device_groups.values()],
            )
        )

    # ---- Step 8: rank cross-institution first ----------------------------
    rings.sort(key=lambda r: (0 if len(r.banks) >= 2 else 1, -r.ring_risk, -r.total_flow_paise))
    for i, ring in enumerate(rings, start=1):
        ring.ring_id = f"ring_{_stable_hash(ring)}"

    return rings


def _stable_hash(ring: DiscoveredRing) -> str:
    import hashlib

    h = hashlib.sha256()
    for m in ring.members:
        h.update(m.encode())
    h.update(str(ring.first_ts).encode())
    return h.hexdigest()[:12]
