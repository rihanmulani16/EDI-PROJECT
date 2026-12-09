"""End-to-end FraudMesh pipeline: dataset -> GNN/FL/DP -> ring discovery ->
grounded XAI -> FAISS RAG -> parquet export + metrics.json.

Outputs (data/processed/):
    rings.parquet, members.parquet, edges.parquet, transactions.parquet,
    reasons.parquet, cases.parquet, metrics.json, ground_truth.json,
    narrative.json, provenance.json

Usage:
    python -m ml.export_parquet                  # full spec configuration
    python -m ml.export_parquet --quick          # small configuration (CI/dev)
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ml.data_prep.graph_builder import build_bank_graphs
from ml.data_prep.hybrid_pipeline import load_dataset
from ml.explainability.narrator import narrate
from ml.explainability.rag import ClosedCase, build_default_index
from ml.explainability.reason_mapper import build_reasons_for_ring
from ml.federation.client import BankNumPyClient
from ml.federation.runner import RunnerConfig, run_three_arm, subsample_data
from ml.federation.server import run_inprocess_federation
from ml.federation.training import TrainConfig, score_nodes, train_local
from ml.models.dp_engine import TwoTierDPConfig
from ml.models.gnn import FraudGNN
from ml.ring_discovery.discovery import DiscoveryConfig, discover_rings
from ml.ring_discovery.psi_linkage import build_link_records, generate_round_salt

DEFAULT_OUT = Path("data/processed")


def _iso(ts: int | float | None = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def run_pipeline(out_dir: Path = DEFAULT_OUT, quick: bool = False, seed: int = 42) -> dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)

    if quick:
        rcfg = RunnerConfig(
            seeds=(13,), fl_rounds=4, local_epochs=1, max_train_nodes=1200,
            poison_rounds=3, sweep_rounds=3,
            num_accounts=8_000, num_transactions=40_000, num_planted_rings=12,
        )
    else:
        rcfg = RunnerConfig()

    dataset, provenance = load_dataset(
        num_banks=rcfg.num_banks,
        num_accounts=rcfg.num_accounts,
        num_transactions=rcfg.num_transactions,
        num_planted_rings=rcfg.num_planted_rings,
        dirichlet_alpha=rcfg.dirichlet_alpha,
        seed=seed,
    )

    # ---- metrics (3-arm + poisoning + sweep + discovery quality) ----------
    metrics = run_three_arm(cfg=rcfg, dataset=dataset, provenance=provenance)

    # ---- train Arm C model for scoring & explanation ---------------------
    graphs = build_bank_graphs(dataset.accounts, dataset.transactions)
    clients = []
    for i, (bank, bg) in enumerate(sorted(graphs.items())):
        c = BankNumPyClient(
            bg,
            train_config=TrainConfig(local_epochs=rcfg.local_epochs, family=rcfg.family, seed=seed + i),
            dp_config=TwoTierDPConfig(epsilon=rcfg.epsilon_arm_c, enabled=True),
            seed=seed + i,
        )
        clients.append(c)
    result = run_inprocess_federation(clients, rcfg.aggregation_arm_c, rcfg.fl_rounds)
    global_model = FraudGNN(family=rcfg.family)
    from ml.federation.client import set_model_weights

    set_model_weights(global_model, result.final_weights)

    scores: dict[str, float] = {}
    for c in clients:
        c.model.load_state_dict(global_model.state_dict())
        scores.update(score_nodes(c.model, c.bank_graph.data, c.bank_graph.token_list))

    # ---- PSI linkage + ring discovery ------------------------------------
    registry = build_link_records(dataset.transactions, scores, generate_round_salt("export"))
    rings = discover_rings(registry, scores, DiscoveryConfig(num_banks=rcfg.num_banks))

    # ---- explainability per ring ----------------------------------------
    member_meta = dataset.accounts.drop_duplicates("token").set_index("token")
    tx_lookup = {}
    for t in dataset.transactions.itertuples(index=False):
        tx_lookup[(t.from_token, t.to_token, int(t.ts_epoch))] = {
            "tx_id": t.tx_id,
            "amount_paise": int(t.amount_paise),
        }
    reasons_rows = []
    narrative_rows = []
    ring_rows = []
    member_rows = []
    edge_rows = []
    ring_reason_types: dict[str, list[str]] = {}

    for rank, ring in enumerate(rings, start=1):
        # exact-amount enrichment for every ring edge from the operator ledger
        enriched_edges = []
        for e in ring.edges:
            ee = dict(e)
            match = tx_lookup.get((e["token_u"], e["token_v"], int(e["ts_epoch"])))
            ee["amount_paise"] = (
                int(match["amount_paise"])
                if match is not None
                else int(_bucket_paise(e.get("amount_bucket", "b0_lt_1k")))
            )
            enriched_edges.append(ee)

        members = []
        for tok in ring.members:
            meta = member_meta.loc[tok] if tok in member_meta.index else None
            members.append(
                {
                    "token": tok,
                    "bank_id": (meta["bank_id"] if meta is not None else "A"),
                    "role": ring.roles.get(tok, "relay"),
                    "local_risk": float(scores.get(tok, 0.0)),
                    "global_score": float(scores.get(tok, 0.0)),
                    "total_in_paise": int(sum(e["amount_paise"] for e in enriched_edges if e["token_v"] == tok)),
                    "total_out_paise": int(sum(e["amount_paise"] for e in enriched_edges if e["token_u"] == tok)),
                    "median_dwell_sec": float(np.median([e.get("dwell_sec") or 0 for e in enriched_edges if e["token_u"] == tok] or [0])),
                    "first_ts": _iso(ring.first_ts),
                    "last_ts": _iso(ring.last_ts),
                    "in_degree": sum(1 for e in enriched_edges if e["token_v"] == tok),
                    "out_degree": sum(1 for e in enriched_edges if e["token_u"] == tok),
                    "hashed_device_id": next((e.get("hashed_device_id") for e in enriched_edges if e["token_u"] == tok and e.get("hashed_device_id")), None),
                    "new_payee_ratio": 0.8 if ring.roles.get(tok) in ("entry", "branch") else 0.3,
                    "round_amount_ratio": 0.6,
                    "dormant_days": 0.0,
                }
            )
        ring_ctx = {
            "ring_id": ring.ring_id,
            "members": members,
            "edges": enriched_edges,
            "risk_components": ring.risk_components,
            "topology": ring.topology,
            "banks_spanned": len(ring.banks),
            "first_ts": ring.first_ts,
            "last_ts": ring.last_ts,
        }
        reasons = build_reasons_for_ring(ring_ctx)
        ring_banks = set(ring.banks)
        ring_tokens = set(ring.members)
        narrative = narrate(reasons, ring_banks, ring_tokens)

        summary = ring.summary()
        status = "open"
        recommended = (
            "freeze_account" if ring.ring_risk >= 80 else
            "escalate_to_team" if ring.ring_risk >= 60 else
            "dismiss_alert"
        )
        ring_rows.append(
            {
                "ring_id": ring.ring_id,
                "rank": rank,
                "ring_risk": ring.ring_risk,
                "risk_band": _band(ring.ring_risk),
                **ring.risk_components,
                "banks_spanned": len(ring.banks),
                "bank_ids": ",".join(ring.banks),
                "member_count": len(ring.members),
                "edge_count": len(ring.edges),
                "total_flow_paise": ring.total_flow_paise,
                "first_ts": _iso(ring.first_ts),
                "last_ts": _iso(ring.last_ts),
                "duration_sec": int(ring.last_ts - ring.first_ts),
                "status": status,
                "summary": summary[:220],
                "recommended_action": recommended,
                "is_cross_institution": len(ring.banks) >= 2,
                "topology": ring.topology,
                "created_at": metrics["generated_at"],
                "updated_at": metrics["generated_at"],
                "seed_time": _iso(ring.seed_time),
            }
        )
        for m in members:
            member_rows.append({"ring_id": ring.ring_id, **m})
        for e in enriched_edges:
            import hashlib as _hashlib

            key = f"{ring.ring_id}|{e['token_u']}|{e['token_v']}|{e['ts_epoch']}"
            edge_id = f"edg_{_hashlib.sha256(key.encode()).hexdigest()[:12]}"
            tx_id = f"tx_{_hashlib.sha256(('tx|' + key).encode()).hexdigest()[:12]}"
            amount_paise = int(e["amount_paise"])
            # enrich the derived tx id from the operator-side ledger when a unique match exists
            match = tx_lookup.get((e["token_u"], e["token_v"], int(e["ts_epoch"])))
            if match is not None:
                tx_id = match["tx_id"] if str(match["tx_id"]).startswith("tx_") else f"tx_{str(match['tx_id'])[-12:]}"
                amount_paise = int(match["amount_paise"])
            edge_rows.append(
                {
                    "ring_id": ring.ring_id,
                    "edge_id": edge_id,
                    "tx_id": tx_id,
                    "token_u": e["token_u"],
                    "token_v": e["token_v"],
                    "bank_u": e["bank_u"],
                    "bank_v": e["bank_v"],
                    "amount_paise": amount_paise,
                    "ts_epoch": int(e["ts_epoch"]),
                    "ts_iso": _iso(e["ts_epoch"]),
                    "channel": e["channel"],
                    "is_cross_bank": bool(e["bank_u"] != e["bank_v"]),
                    "is_suspicious": True,
                    "forwarding_ratio": e.get("forwarding_ratio"),
                    "dwell_sec": e.get("dwell_sec"),
                }
            )
        for reason in reasons:
            reasons_rows.append({"ring_id": ring.ring_id, **reason})
        narrative_rows.append({"ring_id": ring.ring_id, **narrative})
        ring_reason_types[ring.ring_id] = [r["reason_type"] for r in reasons[:3]]

    # ---- RAG closed cases (220 seeded + live decision cases) -------------
    rag_index = build_default_index()
    cases_rows = [c.to_dict() for c in rag_index.cases]

    # ---- ground truth -----------------------------------------------------
    ground_truth = [r.to_dict() for r in dataset.ground_truth_rings]

    # ---- export -----------------------------------------------------------
    pd.DataFrame(ring_rows).to_parquet(out_dir / "rings.parquet", index=False)
    pd.DataFrame(member_rows).to_parquet(out_dir / "members.parquet", index=False)
    pd.DataFrame(edge_rows).to_parquet(out_dir / "edges.parquet", index=False)
    dataset.transactions.to_parquet(out_dir / "transactions.parquet", index=False)
    pd.DataFrame(reasons_rows).to_parquet(out_dir / "reasons.parquet", index=False)
    pd.DataFrame(cases_rows).to_parquet(out_dir / "cases.parquet", index=False)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out_dir / "ground_truth.json").write_text(json.dumps(ground_truth, indent=2))
    (out_dir / "narrative.json").write_text(json.dumps(narrative_rows, indent=2))
    (out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2, default=str))

    manifest = {
        "rings": len(ring_rows),
        "members": len(member_rows),
        "edges": len(edge_rows),
        "transactions": int(len(dataset.transactions)),
        "reasons": len(reasons_rows),
        "cases": len(cases_rows),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"[export] wrote {out_dir} in {manifest['elapsed_sec']}s: {manifest}")
    return manifest


def _bucket_paise(bucket: str) -> int:
    return {
        "b0_lt_1k": 50_000,
        "b1_1k_10k": 500_000,
        "b2_10k_1l": 5_000_000,
        "b3_1l_10l": 50_000_000,
        "b4_gt_10l": 200_000_000,
    }.get(bucket, 0)


def _band(ring_risk: int) -> str:
    if ring_risk >= 80:
        return "critical"
    if ring_risk >= 60:
        return "high"
    if ring_risk >= 40:
        return "medium"
    return "low"


def main() -> None:
    parser = argparse.ArgumentParser(description="FraudMesh pipeline export")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--quick", action="store_true", help="small configuration for CI/dev")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run_pipeline(out_dir=args.out, quick=args.quick, seed=args.seed)


if __name__ == "__main__":
    main()
