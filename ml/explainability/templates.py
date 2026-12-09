"""Deterministic offline template narrator.

Every rendered sentence cites the evidence ids it draws from and formats
numbers straight from the evidence values, so it always passes the
Zero-Hallucination Validator.
"""

from __future__ import annotations

from typing import Any

from ml.explainability.validator import ZeroHallucinationValidator


def _fmt_inr_lakh(paise: float) -> str:
    lakh = paise / 10_000_000.0
    return f"Rs.{lakh:.2f}L"


def _fmt_min(sec: float) -> str:
    return f"{sec / 60.0:.0f} minutes"


def _fmt_pct(ratio: float) -> str:
    return f"{ratio * 100.0:.1f}%"


# reason_type -> builder(evidence subset) -> list[(sentence, cites)]
def _rapid_pass_through(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    out = []
    dwell_id = next((k for k, v in evs.items() if v["metric"] == "median_dwell_sec"), None)
    fwd_id = next((k for k, v in evs.items() if v["metric"] == "forwarding_ratio"), None)
    if dwell_id:
        out.append(
            (
                f"A median dwell time of {_fmt_min(float(evs[dwell_id]['value']))} between inbound credits and onward transfers shows rapid pass-through behaviour.",
                [dwell_id],
            )
        )
    if fwd_id:
        out.append(
            (
                f"Each hop forwarded {_fmt_pct(float(evs[fwd_id]['value']))} of the received amount, leaving almost no economic residue at the intermediate accounts.",
                [fwd_id],
            )
        )
    return out


def _amount_splitting(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    out = []
    count_id = next((k for k, v in evs.items() if v["metric"] == "split_payments_count"), None)
    amt_id = next((k for k, v in evs.items() if v["metric"] == "split_total_paise"), None)
    parts = []
    cites = []
    if count_id:
        parts.append(f"{int(float(evs[count_id]['value']))} near-equal transfers")
        cites.append(count_id)
    if amt_id:
        parts.append(f"totalling {_fmt_inr_lakh(float(evs[amt_id]['value']))}")
        cites.append(amt_id)
    if parts:
        out.append(("The funds were divided into " + " ".join(parts) + ", a classic amount-splitting pattern.", cites))
    return out


def _new_payee_burst(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    rid = next((k for k, v in evs.items() if v["metric"] == "new_payee_ratio"), None)
    if not rid:
        return []
    return [
        (
            f"{_fmt_pct(float(evs[rid]['value']))} of the outbound payments went to payees first seen within the same day, indicating a new-payee burst.",
            [rid],
        )
    ]


def _fan_in_fan_out(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    in_id = next((k for k, v in evs.items() if v["metric"] == "fan_in_count"), None)
    out_id = next((k for k, v in evs.items() if v["metric"] == "fan_out_count"), None)
    out = []
    if in_id and out_id:
        out.append(
            (
                f"The account collected funds from {int(float(evs[in_id]['value']))} sources and dispersed them to {int(float(evs[out_id]['value']))} payees, forming a fan-in fan-out structure.",
                [in_id, out_id],
            )
        )
    return out


def _round_amount(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    rid = next((k for k, v in evs.items() if v["metric"] == "round_amount_ratio"), None)
    if not rid:
        return []
    return [
        (
            f"{_fmt_pct(float(evs[rid]['value']))} of the ring's transfers used round amounts, consistent with negotiated mule pricing.",
            [rid],
        )
    ]


def _shared_device(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    cid = next((k for k, v in evs.items() if v["metric"] == "shared_device_banks"), None)
    if not cid:
        return []
    count = int(float(evs[cid]["value"]))
    word = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}.get(count, str(count))
    return [
        (
            f"{word} ring accounts in different banks shared a device fingerprint, a strong cross-institution coordination signal.",
            [cid],
        )
    ]


def _dormant_reactivation(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    rid = next((k for k, v in evs.items() if v["metric"] == "dormant_days"), None)
    if not rid:
        return []
    return [
        (
            f"The account had been dormant for {float(evs[rid]['value']):.0f} days before this activity, matching the dormant-reactivation mule profile.",
            [rid],
        )
    ]


def _cash_out_terminal(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    rid = next((k for k, v in evs.items() if v["metric"] == "cash_out_paise"), None)
    if not rid:
        return []
    return [
        (
            f"Terminal cash-out of {_fmt_inr_lakh(float(evs[rid]['value']))} closes the chain, the irreversible end-state of mule layering.",
            [rid],
        )
    ]


def _ring_topology(evs: dict[str, dict[str, Any]]) -> list[tuple[str, list[str]]]:
    tid = next((k for k, v in evs.items() if v["metric"] == "topology_match_score"), None)
    bid = next((k for k, v in evs.items() if v["metric"] == "banks_spanned"), None)
    out = []
    parts, cites = [], []
    if tid:
        parts.append(f"a topology-match score of {float(evs[tid]['value']):.2f}")
        cites.append(tid)
    if bid:
        parts.append(f"spanning {int(float(evs[bid]['value']))} banks")
        cites.append(bid)
    if parts:
        out.append(("The ring matches known mule topologies with " + " and ".join(parts) + ".", cites))
    return out


_BUILDERS = {
    "RAPID_PASS_THROUGH": _rapid_pass_through,
    "AMOUNT_SPLITTING": _amount_splitting,
    "NEW_PAYEE_BURST": _new_payee_burst,
    "FAN_IN_FAN_OUT": _fan_in_fan_out,
    "ROUND_AMOUNT": _round_amount,
    "SHARED_DEVICE_CROSS_BANK": _shared_device,
    "DORMANT_REACTIVATION": _dormant_reactivation,
    "CASH_OUT_TERMINAL": _cash_out_terminal,
    "RING_TOPOLOGY_MATCH": _ring_topology,
}


def render_template_narrative(
    reasons: list[dict[str, Any]],
    ring_banks: set[str],
    ring_tokens: set[str],
) -> dict[str, Any]:
    """Render the deterministic narrative and self-validate it."""
    evidence: dict[str, dict[str, Any]] = {}
    for reason in reasons:
        for ev in reason.get("evidence", []):
            evidence[ev["evidence_id"]] = ev

    sentences: list[dict[str, Any]] = []
    for reason in reasons[:5]:
        builder = _BUILDERS.get(reason["reason_type"])
        if builder is None:
            continue
        evs = {ev["evidence_id"]: ev for ev in reason.get("evidence", [])}
        for text, cites in builder(evs):
            sentences.append({"sentence": text, "cites": cites})

    if not sentences:
        sentences = [
            {
                "sentence": "The ring's activity deviates from normal peer-to-peer patterns on the recorded evidence.",
                "cites": [next(iter(evidence))] if evidence else [],
            }
        ]
        if not sentences[0]["cites"]:
            raise ValueError("cannot render narrative without evidence")

    validator = ZeroHallucinationValidator(evidence, ring_banks, ring_tokens)
    result = validator.validate(sentences)
    if not result.ok:
        # Deterministic fallback: reduce to one sentence per single-evidence citation
        safe = []
        for reason in reasons:
            for ev in reason.get("evidence", []):
                if isinstance(ev.get("value"), (int, float)):
                    safe.append(
                        {
                            "sentence": f"Recorded value for {ev['metric']} is {float(ev['value']):.6g} ({ev['unit']}).",
                            "cites": [ev["evidence_id"]],
                        }
                    )
                    break
        sentences = safe[:5]
        result = validator.validate(sentences)
        if not result.ok:
            raise ValueError(f"template narrative failed validation: {result.failures}")

    return {
        "provider": "template",
        "validated": True,
        "fallback_used": True,
        "sentences": sentences,
        "attribution_label": "FraudMesh template narrator (offline)",
    }
