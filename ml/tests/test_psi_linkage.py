"""Required test: PSI linkage shares no raw PII — registry field set is frozen."""

import re

import pandas as pd
import pytest

from ml.ring_discovery.psi_linkage import (
    LINK_RECORD_FIELDS,
    FederationLinkRegistry,
    amount_bucket,
    build_link_records,
    ecdh_psi_intersection,
    ecdh_verify_shared,
    generate_round_salt,
    salted_token,
)

ACC_RE = re.compile(r"^acc_[0-9a-f]{32}$")


def test_psi_linkage_no_raw_pii(tiny_dataset):
    ds, _ = tiny_dataset
    scores = {t: 0.9 for t in ds.accounts["token"].unique()}
    registry = build_link_records(ds.transactions, scores, generate_round_salt("pii"))
    assert len(registry) > 0

    for record in registry.records():
        # exactly the frozen field set — nothing else can ever appear
        assert set(record.keys()) == set(LINK_RECORD_FIELDS)
        assert ACC_RE.match(record["token_u"]), record["token_u"]
        assert ACC_RE.match(record["token_v"]), record["token_v"]
        assert re.match(r"^[A-F]$", record["bank_u"])
        assert re.match(r"^[A-F]$", record["bank_v"])
        assert record["hashed_device_id"] is None or re.match(r"^dev_[0-9a-f]{16}$", record["hashed_device_id"])
        # no raw PII values can appear: every field is a pseudonym, an enum-ish
        # code, a numeric measurement, or null
        allowed_str = re.compile(r"^(acc_[0-9a-f]{32}|dev_[0-9a-f]{16}|[A-F]|b[0-4]_[a-z0-9_]+|P2P|P2M|TRANSFER|CASH_OUT|UPI_COLLECT)$")
        for key, value in record.items():
            if isinstance(value, str):
                assert allowed_str.match(value), (key, value)
                assert "@" not in value
                assert "+" not in value

    # the registry rejects any extra field (raw PII cannot be smuggled in)
    with pytest.raises(ValueError, match="forbidden fields"):
        registry.add(
            {
                "token_u": "acc_" + "a" * 32,
                "token_v": "acc_" + "b" * 32,
                "bank_u": "A",
                "bank_v": "B",
                "amount_bucket": "b1_1k_10k",
                "ts_epoch": 1,
                "channel": "P2P",
                "local_risk_u": 0.5,
                "local_risk_v": 0.5,
                "hashed_device_id": None,
                "phone_number": "9876543210",
            }
        )


def test_threshold_gating():
    df = pd.DataFrame(
        [
            {
                "tx_id": "tx1", "ts_epoch": 100, "from_token": "acc_" + "1" * 32,
                "from_bank": "A", "to_token": "acc_" + "2" * 32, "to_bank": "B",
                "amount_paise": 5_000_000, "channel": "P2P", "is_laundering": 0,
                "ground_truth_ring_id": None, "hashed_device_id": None,
            }
        ]
    )
    scores_low = {"acc_" + "1" * 32: 0.3, "acc_" + "2" * 32: 0.2}
    assert len(build_link_records(df, scores_low, generate_round_salt("t"))) == 0
    scores_high = {"acc_" + "1" * 32: 0.5, "acc_" + "2" * 32: 0.2}
    assert len(build_link_records(df, scores_high, generate_round_salt("t"))) == 1


def test_salted_tokens_are_round_specific():
    t1 = salted_token("bankA|12345", generate_round_salt("round-1"))
    t2 = salted_token("bankA|12345", generate_round_salt("round-2"))
    assert ACC_RE.match(t1)
    assert t1 != t2  # per-round salt rotates pseudonyms


def test_ecdh_psi_intersection():
    shared, alice_priv, bob_priv = ecdh_psi_intersection(
        ["acc1", "acc2", "acc3"], ["acc2", "acc3", "acc4"], context=b"t"
    )
    assert shared == ["acc2", "acc3"]
    assert ecdh_verify_shared("acc2", "acc2", alice_priv, bob_priv)
    assert not ecdh_verify_shared("acc1", "acc4", alice_priv, bob_priv)


def test_amount_buckets():
    assert amount_bucket(500) == "b0_lt_1k"
    assert amount_bucket(500_000) == "b1_1k_10k"
    assert amount_bucket(5_000_000) == "b2_10k_1l"
    assert amount_bucket(50_000_000) == "b3_1l_10l"
    assert amount_bucket(500_000_000) == "b4_gt_10l"
