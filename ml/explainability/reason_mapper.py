"""Map GNNExplainer + SHAP attributions into the fixed 9-reason taxonomy.

Each emitted ``Reason`` carries citation-addressable ``EvidenceItem``s so the
narrative validator can check every rendered number.
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

from ml.data_prep.graph_builder import NODE_FEATURE_NAMES

REASON_ORDER = [
    "RAPID_PASS_THROUGH",
    "AMOUNT_SPLITTING",
    "NEW_PAYEE_BURST",
    "FAN_IN_FAN_OUT",
    "ROUND_AMOUNT",
    "SHARED_DEVICE_CROSS_BANK",
    "DORMANT_REACTIVATION",
    "CASH_OUT_TERMINAL",
    "RING_TOPOLOGY_MATCH",
]


def _eid(prefix: str, key: str) -> str:
    return f"evd_{prefix}_{hashlib.sha256(key.encode()).hexdigest()[:6]}"


def _reason_id(reason_type: str, key: str) -> str:
    return f"rsn_{reason_type.lower()}_{hashlib.sha256(key.encode()).hexdigest()[:4]}"


def build_reasons_for_ring(
    ring_ctx: dict[str, Any],
    feature_attribution: dict[str, float] | None = None,
    max_reasons: int = 9,
) -> list[dict[str, Any]]:
    """Build the ranked reason list for one ring.

    ``ring_ctx`` fields:
        members: list of member dicts (token, bank_id, role, median_dwell_sec,
                 total_in_paise, total_out_paise, ...)
        edges: list of edge dicts (amount_paise, dwell_sec, forwarding_ratio,
               is_cross_bank, channel, hashed_device_id, ...)
        risk_components: dict
        topology: str
        banks_spanned: int
        first_ts / last_ts: int
    ``feature_attribution``: optional {node_feature_name: |SHAP|+|GNNExplainer|}
        used to weight reasons transparently.
    """
    members = ring_ctx.get("members", [])
    edges = ring_ctx.get("edges", [])
    rc = ring_ctx.get("risk_components", {})
    key = ring_ctx.get("ring_id", "ring")
    reasons: list[dict[str, Any]] = []

    dwells = [m.get("median_dwell_sec") for m in members if m.get("median_dwell_sec") is not None]
    fwds = [e.get("forwarding_ratio") for e in edges if e.get("forwarding_ratio") is not None]

    # 1. RAPID_PASS_THROUGH
    if dwells and fwds:
        med_dwell = float(np.median(dwells))
        med_fwd = float(np.median(fwds))
        if med_dwell <= 1800 and 0.85 <= med_fwd <= 1.05:
            reasons.append(
                {
                    "reason_type": "RAPID_PASS_THROUGH",
                    "weight": float(rc.get("pass_through", 0.5)),
                    "headline": "Funds forwarded nearly intact within minutes",
                    "evidence": [
                        {
                            "evidence_id": _eid("dwell", key),
                            "metric": "median_dwell_sec",
                            "value": med_dwell,
                            "unit": "sec",
                            "subject_token": members[0]["token"] if members else None,
                            "bank_id": members[0].get("bank_id") if members else None,
                            "source": "ring_discovery",
                        },
                        {
                            "evidence_id": _eid("fwd", key),
                            "metric": "forwarding_ratio",
                            "value": round(med_fwd, 4),
                            "unit": "ratio",
                            "subject_token": members[0]["token"] if members else None,
                            "bank_id": members[0].get("bank_id") if members else None,
                            "source": "ledger",
                        },
                    ],
                }
            )

    # 2. AMOUNT_SPLITTING
    out_edges: dict[str, list[int]] = {}
    for e in edges:
        out_edges.setdefault(e["token_u"], []).append(int(e["amount_paise"]))
    for token, amounts in out_edges.items():
        if len(amounts) >= 3:
            spread = (max(amounts) - min(amounts)) / max(1, max(amounts))
            if spread <= 0.2:
                reasons.append(
                    {
                        "reason_type": "AMOUNT_SPLITTING",
                        "weight": float(rc.get("amount_concentration", 0.4)),
                        "headline": "Near-equal transfers split the payload",
                        "evidence": [
                            {
                                "evidence_id": _eid("splitn", key + token),
                                "metric": "split_payments_count",
                                "value": len(amounts),
                                "unit": "count",
                                "subject_token": token,
                                "bank_id": None,
                                "source": "ledger",
                            },
                            {
                                "evidence_id": _eid("splitamt", key + token),
                                "metric": "split_total_paise",
                                "value": int(sum(amounts)),
                                "unit": "paise",
                                "subject_token": token,
                                "bank_id": None,
                                "source": "ledger",
                            },
                        ],
                    }
                )
                break

    # 3. NEW_PAYEE_BURST
    high_new = [m for m in members if m.get("new_payee_ratio", 0) >= 0.6]
    if high_new:
        m = high_new[0]
        reasons.append(
            {
                "reason_type": "NEW_PAYEE_BURST",
                "weight": float(rc.get("velocity", 0.4)),
                "headline": "Sudden burst of payments to brand-new payees",
                "evidence": [
                    {
                        "evidence_id": _eid("newpayee", key),
                        "metric": "new_payee_ratio",
                        "value": float(m.get("new_payee_ratio", 0.0)),
                        "unit": "ratio",
                        "subject_token": m["token"],
                        "bank_id": m.get("bank_id"),
                        "source": "ring_discovery",
                    }
                ],
            }
        )

    # 4. FAN_IN_FAN_OUT
    in_deg = {m["token"]: m.get("in_degree", 0) for m in members}
    out_deg = {m["token"]: m.get("out_degree", 0) for m in members}
    fan_nodes = [m for m in members if in_deg.get(m["token"], 0) >= 2 and out_deg.get(m["token"], 0) >= 2]
    if fan_nodes or ring_ctx.get("topology") in ("fan_out", "fan_in", "gather_scatter", "scatter_gather"):
        m = fan_nodes[0] if fan_nodes else members[0]
        reasons.append(
            {
                "reason_type": "FAN_IN_FAN_OUT",
                "weight": float(rc.get("topology_match", 0.4)),
                "headline": "Converge-then-disperse fan structure",
                "evidence": [
                    {
                        "evidence_id": _eid("fanin", key),
                        "metric": "fan_in_count",
                        "value": int(in_deg.get(m["token"], 0)),
                        "unit": "count",
                        "subject_token": m["token"],
                        "bank_id": m.get("bank_id"),
                        "source": "ring_discovery",
                    },
                    {
                        "evidence_id": _eid("fanout", key),
                        "metric": "fan_out_count",
                        "value": int(out_deg.get(m["token"], 0)),
                        "unit": "count",
                        "subject_token": m["token"],
                        "bank_id": m.get("bank_id"),
                        "source": "ring_discovery",
                    },
                ],
            }
        )

    # 5. ROUND_AMOUNT
    round_vals = [m.get("round_amount_ratio", 0.0) for m in members]
    if round_vals and float(np.mean(round_vals)) >= 0.5:
        reasons.append(
            {
                "reason_type": "ROUND_AMOUNT",
                "weight": float(rc.get("amount_concentration", 0.3)),
                "headline": "Round-amount transfers suggest negotiated pricing",
                "evidence": [
                    {
                        "evidence_id": _eid("round", key),
                        "metric": "round_amount_ratio",
                        "value": round(float(np.mean(round_vals)), 4),
                        "unit": "ratio",
                        "subject_token": members[0]["token"] if members else None,
                        "bank_id": None,
                        "source": "ledger",
                    }
                ],
            }
        )

    # 6. SHARED_DEVICE_CROSS_BANK
    dev_banks: dict[str, set[str]] = {}
    for m in members:
        if m.get("hashed_device_id"):
            dev_banks.setdefault(m["hashed_device_id"], set()).add(m["bank_id"])
    shared = {d: b for d, b in dev_banks.items() if len(b) >= 2}
    if shared:
        reasons.append(
            {
                "reason_type": "SHARED_DEVICE_CROSS_BANK",
                "weight": float(rc.get("device_correlation", 0.5)),
                "headline": "Same hashed device used across banks",
                "evidence": [
                    {
                        "evidence_id": _eid("devshare", key),
                        "metric": "shared_device_banks",
                        "value": max(len(b) for b in shared.values()),
                        "unit": "count",
                        "subject_token": members[0]["token"] if members else None,
                        "bank_id": None,
                        "source": "device_link",
                    }
                ],
            }
        )

    # 7. DORMANT_REACTIVATION
    dormant = [m for m in members if m.get("dormant_days", 0) >= 30]
    if dormant:
        m = dormant[0]
        reasons.append(
            {
                "reason_type": "DORMANT_REACTIVATION",
                "weight": 0.3,
                "headline": "Dormant account reactivated for the chain",
                "evidence": [
                    {
                        "evidence_id": _eid("dormant", key),
                        "metric": "dormant_days",
                        "value": float(m.get("dormant_days", 0)),
                        "unit": "none",
                        "subject_token": m["token"],
                        "bank_id": m.get("bank_id"),
                        "source": "ledger",
                    }
                ],
            }
        )

    # 8. CASH_OUT_TERMINAL
    cash_out_members = [m for m in members if m.get("role") == "cash_out"]
    if cash_out_members:
        m = cash_out_members[0]
        cash_amt = sum(int(e["amount_paise"]) for e in edges if e["token_v"] == m["token"])
        reasons.append(
            {
                "reason_type": "CASH_OUT_TERMINAL",
                "weight": 0.6,
                "headline": "Terminal cash-out closes the chain",
                "evidence": [
                    {
                        "evidence_id": _eid("cashout", key),
                        "metric": "cash_out_paise",
                        "value": int(cash_amt),
                        "unit": "paise",
                        "subject_token": m["token"],
                        "bank_id": m.get("bank_id"),
                        "source": "ledger",
                    }
                ],
            }
        )

    # 9. RING_TOPOLOGY_MATCH
    reasons.append(
        {
            "reason_type": "RING_TOPOLOGY_MATCH",
            "weight": float(rc.get("topology_match", 0.5)),
            "headline": "Ring shape matches known mule topologies",
            "evidence": [
                {
                    "evidence_id": _eid("topo", key),
                    "metric": "topology_match_score",
                    "value": round(float(rc.get("topology_match", 0.5)), 4),
                    "unit": "score",
                    "subject_token": None,
                    "bank_id": None,
                    "source": "ring_discovery",
                },
                {
                    "evidence_id": _eid("banks", key),
                    "metric": "banks_spanned",
                    "value": int(ring_ctx.get("banks_spanned", len({m.get('bank_id') for m in members}))),
                    "unit": "count",
                    "subject_token": None,
                    "bank_id": None,
                    "source": "ring_discovery",
                },
            ],
        }
    )

    # weight adjustments from transparent feature attribution (GNNExplainer/SHAP)
    if feature_attribution:
        boost_names = set(sorted(feature_attribution, key=feature_attribution.get, reverse=True)[:5])
        for r in reasons:
            if r["reason_type"] in ("RAPID_PASS_THROUGH", "NEW_PAYEE_BURST") and "flow_through_ratio" in boost_names:
                r["weight"] = min(1.0, r["weight"] + 0.1)

    reasons.sort(key=lambda r: -r["weight"])
    for r in reasons:
        r["reason_id"] = _reason_id(r["reason_type"], key)
    return reasons[:max_reasons]


def top_feature_attributions(
    shap_values: np.ndarray | list[float],
    node_mask_row: np.ndarray | list[float] | None = None,
) -> dict[str, float]:
    """Fuse SHAP values with the GNNExplainer attribute mask into one score per feature."""
    shap_arr = np.abs(np.asarray(shap_values, dtype=float)).reshape(-1)[: len(NODE_FEATURE_NAMES)]
    if node_mask_row is not None:
        mask_arr = np.abs(np.asarray(node_mask_row, dtype=float)).reshape(-1)[: len(NODE_FEATURE_NAMES)]
    else:
        mask_arr = np.zeros_like(shap_arr)
    total = shap_arr + mask_arr
    if total.sum() > 0:
        total = total / total.sum()
    return {name: float(v) for name, v in zip(NODE_FEATURE_NAMES, total)}
