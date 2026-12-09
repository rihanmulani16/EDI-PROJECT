"""Required test: the Zero-Hallucination Validator rejects uncited numbers."""

from ml.explainability.templates import render_template_narrative
from ml.explainability.validator import ZeroHallucinationValidator

EVIDENCE = {
    "evd_dwell": {"evidence_id": "evd_dwell", "metric": "median_dwell_sec", "value": 660, "unit": "sec", "source": "ring_discovery"},
    "evd_fwd": {"evidence_id": "evd_fwd", "metric": "forwarding_ratio", "value": 0.998, "unit": "ratio", "source": "ledger"},
    "evd_banks": {"evidence_id": "evd_banks", "metric": "banks_spanned", "value": 3, "unit": "count", "source": "ring_discovery"},
}

RING_BANKS = {"A", "B", "C"}
RING_TOKENS = {"acc_" + "ab" * 16}


def _validator():
    return ZeroHallucinationValidator(EVIDENCE, RING_BANKS, RING_TOKENS)


def test_validator_rejects_uncited_numbers():
    v = _validator()
    # a number not derivable from the cited evidence -> reject
    result = v.validate([{"sentence": "The ring moved 99999 INR in 5 minutes.", "cites": ["evd_dwell"]}])
    assert not result.ok
    assert "not derivable" in result.failures[0].reason


def test_validator_rejects_empty_and_unknown_cites():
    v = _validator()
    assert not v.validate([{"sentence": "Totally fine sentence.", "cites": []}]).ok
    assert not v.validate([{"sentence": "Fine.", "cites": ["evd_nope"]}]).ok


def test_validator_rejects_out_of_ring_token_and_bank():
    v = _validator()
    res = v.validate([{"sentence": "Account acc_" + "cd" * 16 + " is involved.", "cites": ["evd_banks"]}])
    assert not res.ok
    assert "out-of-ring account" in res.failures[0].reason

    res2 = v.validate([{"sentence": "Bank D laundering.", "cites": ["evd_banks"]}])
    assert not res2.ok
    assert "out-of-ring bank" in res2.failures[0].reason


def test_validator_accepts_derivable_numbers():
    v = _validator()
    ok = v.validate(
        [
            {"sentence": "A median dwell time of 11 minutes shows pass-through.", "cites": ["evd_dwell"]},
            {"sentence": "Each hop forwarded 99.8% of the amount.", "cites": ["evd_fwd"]},
            {"sentence": "Three banks were spanned.", "cites": ["evd_banks"]},
        ]
    )
    assert ok.ok, ok.failures


def test_validator_word_numbers_and_unit_conversions():
    v = _validator()
    res = v.validate([{"sentence": "Two of the hops crossed banks.", "cites": ["evd_banks"]}])
    assert not res.ok  # 'Two' != 3
    res2 = v.validate([{"sentence": "The dwell time was 11 minutes total.", "cites": ["evd_dwell"]}])
    assert res2.ok


def test_template_narrative_self_validates():
    reasons = [
        {
            "reason_type": "RAPID_PASS_THROUGH",
            "weight": 0.9,
            "headline": "rapid",
            "evidence": [
                {"evidence_id": "evd_dwell", "metric": "median_dwell_sec", "value": 660, "unit": "sec", "source": "ring_discovery"},
                {"evidence_id": "evd_fwd", "metric": "forwarding_ratio", "value": 0.998, "unit": "ratio", "source": "ledger"},
            ],
        },
        {
            "reason_type": "SHARED_DEVICE_CROSS_BANK",
            "weight": 0.5,
            "headline": "shared device",
            "evidence": [
                {"evidence_id": "evd_dev", "metric": "shared_device_banks", "value": 2, "unit": "count", "source": "device_link"},
            ],
        },
    ]
    narrative = render_template_narrative(reasons, RING_BANKS, RING_TOKENS)
    assert narrative["provider"] == "template"
    assert narrative["validated"] is True
    assert narrative["fallback_used"] is True
    assert len(narrative["sentences"]) >= 2
    v = ZeroHallucinationValidator(
        {ev["evidence_id"]: ev for r in reasons for ev in r["evidence"]},
        RING_BANKS,
        RING_TOKENS,
    )
    result = v.validate(narrative["sentences"])
    assert result.ok, result.failures
