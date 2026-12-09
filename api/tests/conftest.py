"""API test fixtures: a deterministic mini processed corpus + app/client."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from app.main import create_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

EVALUATOR_TOKEN = "fraudmesh-evaluator-token"


def make_mini_processed(out_dir: Path) -> Path:
    """Write a tiny but contract-complete processed corpus."""
    out_dir.mkdir(parents=True, exist_ok=True)

    ring_a = "ring_9f2c41a0b7d3"
    ring_b = "ring_5c0ffee12345"
    t1 = "acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c"
    t2 = "acc_1a2b3c4d5e6f70819203a4b5c6d7e8f9"
    t3 = "acc_77aa88bb99cc00dd11ee22ff33aa44bb"
    t4 = "acc_0f1e2d3c4b5a69788796a5b4c3d2e1f0"
    t5 = "acc_c0ffee1234567890abcdef1234567890"
    t6 = "acc_99887766554433221100ffeeddccbbaa"

    ts = 1765218250

    rings = pd.DataFrame(
        [
            {
                "ring_id": ring_a, "rank": 1, "ring_risk": 87, "risk_band": "critical",
                "pass_through": 0.92, "velocity": 0.85, "cross_bank_spread": 1.0,
                "amount_concentration": 0.70, "device_correlation": 0.75, "topology_match": 0.88,
                "banks_spanned": 3, "bank_ids": "A,B,C", "member_count": 5, "edge_count": 5,
                "total_flow_paise": 482500000,
                "first_ts": "2026-12-08T18:12:44Z", "last_ts": "2026-12-08T18:41:02Z",
                "duration_sec": 1698, "status": "open",
                "summary": "Three-bank chain moved Rs.48.25L through five accounts with near-intact forwarding.",
                "recommended_action": "freeze_account", "is_cross_institution": True,
                "topology": "chain",
                "created_at": "2026-12-09T09:00:00Z", "updated_at": "2026-12-09T09:00:00Z",
                "seed_time": "2026-12-08T18:12:44Z",
            },
            {
                "ring_id": ring_b, "rank": 2, "ring_risk": 64, "risk_band": "high",
                "pass_through": 0.6, "velocity": 0.55, "cross_bank_spread": 0.5,
                "amount_concentration": 0.5, "device_correlation": 0.3, "topology_match": 0.7,
                "banks_spanned": 2, "bank_ids": "A,B", "member_count": 3, "edge_count": 2,
                "total_flow_paise": 85000000,
                "first_ts": "2026-12-07T10:00:00Z", "last_ts": "2026-12-07T12:00:00Z",
                "duration_sec": 7200, "status": "open",
                "summary": "Fan-out from one payer to two family accounts; long dwell, benign devices.",
                "recommended_action": "dismiss_alert", "is_cross_institution": True,
                "topology": "fan_out",
                "created_at": "2026-12-09T09:00:00Z", "updated_at": "2026-12-09T09:00:00Z",
                "seed_time": "2026-12-07T10:00:00Z",
            },
        ]
    )
    rings.to_parquet(out_dir / "rings.parquet", index=False)

    members = pd.DataFrame(
        [
            {"ring_id": ring_a, "token": t1, "bank_id": "A", "role": "entry", "local_risk": 0.83, "global_score": 0.88,
             "total_in_paise": 482500000, "total_out_paise": 482000000, "median_dwell_sec": 660.0,
             "first_ts": "2026-12-08T18:12:44Z", "last_ts": "2026-12-08T18:24:10Z", "in_degree": 1, "out_degree": 2,
             "hashed_device_id": "dev_3fa9c2d17b8e4560", "new_payee_ratio": 0.9, "round_amount_ratio": 0.6, "dormant_days": 0.0},
            {"ring_id": ring_a, "token": t2, "bank_id": "B", "role": "relay", "local_risk": 0.79, "global_score": 0.84,
             "total_in_paise": 240000000, "total_out_paise": 239500000, "median_dwell_sec": 540.0,
             "first_ts": "2026-12-08T18:24:10Z", "last_ts": "2026-12-08T18:33:41Z", "in_degree": 1, "out_degree": 1,
             "hashed_device_id": "dev_3fa9c2d17b8e4560", "new_payee_ratio": 0.2, "round_amount_ratio": 0.5, "dormant_days": 0.0},
            {"ring_id": ring_a, "token": t3, "bank_id": "C", "role": "relay", "local_risk": 0.71, "global_score": 0.77,
             "total_in_paise": 242500000, "total_out_paise": 241800000, "median_dwell_sec": 720.0,
             "first_ts": "2026-12-08T18:25:02Z", "last_ts": "2026-12-08T18:36:55Z", "in_degree": 1, "out_degree": 1,
             "hashed_device_id": None, "new_payee_ratio": 0.3, "round_amount_ratio": 0.4, "dormant_days": 0.0},
            {"ring_id": ring_a, "token": t4, "bank_id": "B", "role": "branch", "local_risk": 0.66, "global_score": 0.72,
             "total_in_paise": 239500000, "total_out_paise": 238900000, "median_dwell_sec": 615.0,
             "first_ts": "2026-12-08T18:33:41Z", "last_ts": "2026-12-08T18:39:12Z", "in_degree": 1, "out_degree": 1,
             "hashed_device_id": None, "new_payee_ratio": 0.2, "round_amount_ratio": 0.3, "dormant_days": 0.0},
            {"ring_id": ring_a, "token": t5, "bank_id": "A", "role": "cash_out", "local_risk": 0.86, "global_score": 0.9,
             "total_in_paise": 480700000, "total_out_paise": 1200000, "median_dwell_sec": 0.0,
             "first_ts": "2026-12-08T18:36:55Z", "last_ts": "2026-12-08T18:41:02Z", "in_degree": 2, "out_degree": 1,
             "hashed_device_id": None, "new_payee_ratio": 0.1, "round_amount_ratio": 0.2, "dormant_days": 0.0},
            {"ring_id": ring_b, "token": t6, "bank_id": "A", "role": "entry", "local_risk": 0.55, "global_score": 0.6,
             "total_in_paise": 85000000, "total_out_paise": 85000000, "median_dwell_sec": 3600.0,
             "first_ts": "2026-12-07T10:00:00Z", "last_ts": "2026-12-07T11:00:00Z", "in_degree": 1, "out_degree": 2,
             "hashed_device_id": None, "new_payee_ratio": 0.8, "round_amount_ratio": 0.9, "dormant_days": 0.0},
        ]
    )
    members.to_parquet(out_dir / "members.parquet", index=False)

    edges = pd.DataFrame(
        [
            {"ring_id": ring_a, "edge_id": "edg_0a1b2c3d4e5f", "tx_id": "tx_1122334455aa", "token_u": t1, "token_v": t2,
             "bank_u": "A", "bank_v": "B", "amount_paise": 240000000, "ts_epoch": ts, "ts_iso": "2026-12-08T18:24:10Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": True, "forwarding_ratio": 0.998, "dwell_sec": 686.0},
            {"ring_id": ring_a, "edge_id": "edg_1a2b3c4d5e6f", "tx_id": "tx_2233445566bb", "token_u": t1, "token_v": t3,
             "bank_u": "A", "bank_v": "C", "amount_paise": 242500000, "ts_epoch": ts + 52, "ts_iso": "2026-12-08T18:25:02Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": True, "forwarding_ratio": 0.997, "dwell_sec": 738.0},
            {"ring_id": ring_a, "edge_id": "edg_2a3b4c5d6e7f", "tx_id": "tx_3344556677cc", "token_u": t2, "token_v": t4,
             "bank_u": "B", "bank_v": "B", "amount_paise": 239500000, "ts_epoch": ts + 571, "ts_iso": "2026-12-08T18:33:41Z",
             "channel": "TRANSFER", "is_cross_bank": False, "is_suspicious": True, "forwarding_ratio": 0.998, "dwell_sec": 571.0},
            {"ring_id": ring_a, "edge_id": "edg_3a4b5c6d7e8f", "tx_id": "tx_4455667788dd", "token_u": t3, "token_v": t5,
             "bank_u": "C", "bank_v": "A", "amount_paise": 241800000, "ts_epoch": ts + 765, "ts_iso": "2026-12-08T18:36:55Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": True, "forwarding_ratio": 0.997, "dwell_sec": 713.0},
            {"ring_id": ring_a, "edge_id": "edg_4a5b6c7d8e9f", "tx_id": "tx_5566778899ee", "token_u": t4, "token_v": t5,
             "bank_u": "B", "bank_v": "A", "amount_paise": 238900000, "ts_epoch": ts + 902, "ts_iso": "2026-12-08T18:39:12Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": True, "forwarding_ratio": 0.998, "dwell_sec": 331.0},
            {"ring_id": ring_b, "edge_id": "edg_5a6b7c8d9e0f", "tx_id": "tx_6677889900ff", "token_u": t6, "token_v": t2,
             "bank_u": "A", "bank_v": "B", "amount_paise": 42500000, "ts_epoch": ts - 86400, "ts_iso": "2026-12-07T10:30:00Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": False, "forwarding_ratio": None, "dwell_sec": None},
            {"ring_id": ring_b, "edge_id": "edg_6a7b8c9d0e1f", "tx_id": "tx_7788990011ab", "token_u": t6, "token_v": t4,
             "bank_u": "A", "bank_v": "B", "amount_paise": 42500000, "ts_epoch": ts - 82800, "ts_iso": "2026-12-07T11:30:00Z",
             "channel": "P2P", "is_cross_bank": True, "is_suspicious": False, "forwarding_ratio": None, "dwell_sec": None},
        ]
    )
    edges.to_parquet(out_dir / "edges.parquet", index=False)

    transactions = pd.DataFrame(
        [
            {"tx_id": "tx_1122334455aa", "ts_epoch": ts, "from_token": t1, "from_bank": "A", "to_token": t2, "to_bank": "B",
             "amount_paise": 240000000, "channel": "P2P", "is_laundering": 1, "ground_truth_ring_id": ring_a,
             "hashed_device_id": "dev_3fa9c2d17b8e4560"},
            {"tx_id": "tx_2233445566bb", "ts_epoch": ts + 52, "from_token": t1, "from_bank": "A", "to_token": t3, "to_bank": "C",
             "amount_paise": 242500000, "channel": "P2P", "is_laundering": 1, "ground_truth_ring_id": ring_a,
             "hashed_device_id": "dev_3fa9c2d17b8e4560"},
            {"tx_id": "tx_3344556677cc", "ts_epoch": ts + 571, "from_token": t2, "from_bank": "B", "to_token": t4, "to_bank": "B",
             "amount_paise": 239500000, "channel": "TRANSFER", "is_laundering": 1, "ground_truth_ring_id": ring_a,
             "hashed_device_id": None},
            {"tx_id": "tx_4455667788dd", "ts_epoch": ts + 765, "from_token": t3, "from_bank": "C", "to_token": t5, "to_bank": "A",
             "amount_paise": 241800000, "channel": "P2P", "is_laundering": 1, "ground_truth_ring_id": ring_a,
             "hashed_device_id": None},
            {"tx_id": "tx_5566778899ee", "ts_epoch": ts + 902, "from_token": t4, "from_bank": "B", "to_token": t5, "to_bank": "A",
             "amount_paise": 238900000, "channel": "P2P", "is_laundering": 1, "ground_truth_ring_id": ring_a,
             "hashed_device_id": None},
            {"tx_id": "tx_6677889900ff", "ts_epoch": ts - 86400, "from_token": t6, "from_bank": "A", "to_token": t2, "to_bank": "B",
             "amount_paise": 42500000, "channel": "P2P", "is_laundering": 0, "ground_truth_ring_id": None,
             "hashed_device_id": None},
            {"tx_id": "tx_7788990011ab", "ts_epoch": ts - 82800, "from_token": t6, "from_bank": "A", "to_token": t4, "to_bank": "B",
             "amount_paise": 42500000, "channel": "P2P", "is_laundering": 0, "ground_truth_ring_id": None,
             "hashed_device_id": None},
        ]
    )
    transactions.to_parquet(out_dir / "transactions.parquet", index=False)

    reasons = pd.DataFrame(
        [
            {"ring_id": ring_a, "reason_id": "rsn_rapid_pass_through_9f2c", "reason_type": "RAPID_PASS_THROUGH",
             "weight": 0.31, "headline": "Funds forwarded nearly intact within minutes",
             "evidence": [
                 {"evidence_id": "evd_median_dwell_sec", "metric": "median_dwell_sec", "value": 660, "unit": "sec",
                  "subject_token": t1, "bank_id": "A", "source": "ring_discovery"},
                 {"evidence_id": "evd_forwarding_ratio", "metric": "forwarding_ratio", "value": 0.998, "unit": "ratio",
                  "subject_token": t1, "bank_id": "A", "source": "ledger"},
             ]},
            {"ring_id": ring_a, "reason_id": "rsn_shared_device_9f2c", "reason_type": "SHARED_DEVICE_CROSS_BANK",
             "weight": 0.22, "headline": "Same hashed device used across banks A and B",
             "evidence": [
                 {"evidence_id": "evd_shared_device", "metric": "shared_device_banks", "value": 2, "unit": "count",
                  "subject_token": t1, "bank_id": None, "source": "device_link"},
             ]},
            {"ring_id": ring_b, "reason_id": "rsn_round_amount_5c0f", "reason_type": "ROUND_AMOUNT",
             "weight": 0.4, "headline": "Round-amount transfers suggest negotiated pricing",
             "evidence": [
                 {"evidence_id": "evd_round_ratio", "metric": "round_amount_ratio", "value": 0.9, "unit": "ratio",
                  "subject_token": t6, "bank_id": "A", "source": "ledger"},
             ]},
        ]
    )
    reasons.to_parquet(out_dir / "reasons.parquet", index=False)

    cases = pd.DataFrame(
        [
            {"case_id": "case_a1b2c3d4e5f6", "ring_id": "ring_5c0ffeeaaaaa", "label": "confirmed_mule",
             "outcome_action": "freeze_account", "decided_by": "analyst_priya", "decided_at": "2026-11-18T14:22:00Z",
             "reason_text": "Four-bank scatter-gather cycle cashed out Rs.61L within 42 minutes; confirmed mule chain.",
             "ring_risk": 91, "banks_spanned": 4, "member_count": 6, "total_flow_paise": 610000000,
             "topology": "scatter_gather",
             "shape_summary": "Scatter-gather: 2 entry accounts fan into 2 relays converging on 1 cash-out across 4 banks.",
             "top_reason_types": ["FAN_IN_FAN_OUT", "SHARED_DEVICE_CROSS_BANK"], "created_at": "2026-11-18T14:22:00Z"},
            {"case_id": "case_b2c3d4e5f6a7", "ring_id": "ring_77aa11bb22cc", "label": "false_positive",
             "outcome_action": "dismiss_alert", "decided_by": "lead_arun", "decided_at": "2026-11-20T09:05:00Z",
             "reason_text": "Family settlement ring during a wedding: round amounts but long dwell times. Dismissed.",
             "ring_risk": 66, "banks_spanned": 2, "member_count": 4, "total_flow_paise": 85000000,
             "topology": "fan_out",
             "shape_summary": "Fan-out from one payer to three family accounts over two days; no onward layering.",
             "top_reason_types": ["ROUND_AMOUNT"], "created_at": "2026-11-20T09:05:00Z"},
            {"case_id": "case_c3d4e5f6a7b8", "ring_id": "ring_99dd33ee44ff", "label": "escalated_pending",
             "outcome_action": "escalate_to_team", "decided_by": "analyst_meera", "decided_at": "2026-12-02T16:40:00Z",
             "reason_text": "Rapid pass-through chain across three banks with shared device. Escalated to task force.",
             "ring_risk": 78, "banks_spanned": 3, "member_count": 5, "total_flow_paise": 312000000,
             "topology": "chain",
             "shape_summary": "Chain of five hops, median dwell 9 minutes, terminal in branch channel.",
             "top_reason_types": ["RAPID_PASS_THROUGH"], "created_at": "2026-12-02T16:40:00Z"},
        ]
    )
    cases.to_parquet(out_dir / "cases.parquet", index=False)

    (out_dir / "narrative.json").write_text(
        json.dumps(
            [
                {
                    "ring_id": ring_a,
                    "provider": "template",
                    "validated": True,
                    "fallback_used": True,
                    "sentences": [
                        {
                            "sentence": "A median dwell time of 11 minutes between inbound credits and onward transfers shows rapid pass-through behaviour.",
                            "cites": ["evd_median_dwell_sec"],
                        },
                        {
                            "sentence": "Each hop forwarded 99.8% of the received amount, leaving almost no economic residue at the intermediate accounts.",
                            "cites": ["evd_forwarding_ratio"],
                        },
                    ],
                    "attribution_label": "FraudMesh template narrator (offline)",
                }
            ]
        )
    )
    sample_metrics = Path(__file__).resolve().parents[2] / "contract" / "sample" / "metrics.json"
    (out_dir / "metrics.json").write_text(sample_metrics.read_text())
    (out_dir / "ground_truth.json").write_text(
        json.dumps(
            [
                {
                    "ring_id": ring_a,
                    "source": "planted_synthetic",
                    "topology": "chain",
                    "member_tokens": [t1, t2, t3, t4, t5],
                    "banks_spanned": 3,
                    "total_flow_paise": 482500000,
                    "first_ts_epoch": ts - 700,
                    "last_ts_epoch": ts + 1000,
                    "dwell_range_sec": {"min": 331, "max": 738},
                    "forwarding_ratio_range": {"min": 0.997, "max": 0.998},
                    "label": "mule_ring",
                }
            ]
        )
    )
    return out_dir


@pytest.fixture(scope="session")
def mini_data_dir(tmp_path_factory):
    return make_mini_processed(tmp_path_factory.mktemp("processed"))


@pytest.fixture(scope="session")
def app(mini_data_dir, tmp_path_factory):
    db_path = tmp_path_factory.mktemp("db") / "test.db"
    application = create_app(database_url=f"sqlite:///{db_path}", data_dir=mini_data_dir)
    return application


@pytest.fixture(scope="session")
def client(app):
    return TestClient(app, base_url="http://testserver")


@pytest.fixture()
def evaluator_headers():
    return {"X-FraudMesh-Role": "evaluator", "X-Evaluator-Token": EVALUATOR_TOKEN}


@pytest.fixture()
def analyst_headers():
    return {"X-FraudMesh-Role": "analyst", "X-FraudMesh-Actor": "analyst_test"}
