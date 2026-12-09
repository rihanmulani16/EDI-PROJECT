"""Zero-Hallucination Validator.

Rejects narrative sentences and forces a deterministic template fallback when
ANY of the following holds:
    * the sentence lacks a valid ``cites[]`` entry, or cites an unknown
      evidence id;
    * the sentence contains a number that cannot be derived from the cited
      evidence values via **deterministic unit conversions only**
      (paise->INR/L/Cr, sec->min/h, ratio->%), allowing rounding to the
      displayed precision;
    * the sentence names an out-of-ring account token or bank.

Word-numbers ("one".."twelve") are matched like digits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

# deterministic unit conversions --------------------------------------------
# evidence unit -> lambda value -> iterable of legal renderings
_CONVERSIONS: dict[str, list] = {
    "paise": [
        ("paise", lambda v: v),
        ("INR", lambda v: v / 100.0),
        ("L", lambda v: v / 10_000_000.0),
        ("Cr", lambda v: v / 1_000_000_000.0),
    ],
    "sec": [
        ("sec", lambda v: v),
        ("min", lambda v: v / 60.0),
        ("h", lambda v: v / 3600.0),
    ],
    "ratio": [
        ("ratio", lambda v: v),
        ("percent", lambda v: v * 100.0),
    ],
    "percent": [
        ("percent", lambda v: v),
        ("ratio", lambda v: v / 100.0),
    ],
    "count": [("count", lambda v: v)],
    "score": [("score", lambda v: v), ("percent", lambda v: v * 100.0)],
    "INR": [("INR", lambda v: v), ("L", lambda v: v / 100_000.0), ("Cr", lambda v: v / 10_000_000.0)],
    "none": [("none", lambda v: v)],
}

_WORD_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}

_TOKEN_RE = re.compile(r"\bacc_[0-9a-f]{32}\b")
_DEV_RE = re.compile(r"\bdev_[0-9a-f]{16}\b")
_NUMBER_RE = re.compile(r"(?<![0-9a-f_])\d[\d,]*(?:\.\d+)?(?![0-9a-f_])")
_BANK_PHRASE_RE = re.compile(r"\bbanks?\s+([A-F](?:\s*(?:,|and)\s*[A-F])*)")
_BANK_SINGLE_RE = re.compile(r"\bBank\s+([A-F])\b")


@dataclass
class ValidationFailure:
    sentence_index: int
    sentence: str
    reason: str


@dataclass
class ValidationResult:
    ok: bool
    failures: list[ValidationFailure] = field(default_factory=list)


def _strip_protected(text: str) -> str:
    text = _TOKEN_RE.sub(" ", text)
    text = _DEV_RE.sub(" ", text)
    return text


def _extract_numbers(text: str) -> list[tuple[float, int]]:
    """Return (value, decimals) for every numeric literal outside tokens."""
    out = []
    for m in _NUMBER_RE.finditer(_strip_protected(text)):
        raw = m.group(0).replace(",", "")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        try:
            out.append((float(raw), decimals))
        except ValueError:
            continue
    for word, val in _WORD_NUMBERS.items():
        if re.search(rf"\b{word}\b", text, flags=re.IGNORECASE):
            out.append((float(val), 0))
    return out


def _candidates_for(value: float, unit: str) -> list[float]:
    conversions = _CONVERSIONS.get(unit, _CONVERSIONS["none"])
    return [fn(value) for _, fn in conversions]


def _number_allowed(num: float, decimals: int, cited_values: Iterable[tuple[float, str]]) -> bool:
    for value, unit in cited_values:
        for cand in _candidates_for(float(value), unit):
            if abs(cand - num) < 1e-9:
                return True
            if decimals == 0:
                if round(cand) == round(num) and abs(cand - num) <= 0.5 + 1e-9:
                    return True
            else:
                if round(cand, decimals) == round(num, decimals):
                    return True
                # allow display rounding e.g. 99.8 vs 99.80
                if abs(cand - num) < 0.5 * 10 ** (-decimals) + 1e-9:
                    return True
    return False


class ZeroHallucinationValidator:
    """Validates narrative sentences against cited evidence and ring context."""

    def __init__(
        self,
        evidence: dict[str, dict[str, Any]],
        ring_banks: set[str],
        ring_tokens: set[str],
    ):
        self.evidence = dict(evidence)
        self.ring_banks = set(ring_banks)
        self.ring_tokens = set(ring_tokens)

    def validate_sentence(self, sentence: str, cites: list[str], index: int = 0) -> ValidationFailure | None:
        if not cites:
            return ValidationFailure(index, sentence, "sentence has empty cites[]")
        unknown = [c for c in cites if c not in self.evidence]
        if unknown:
            return ValidationFailure(index, sentence, f"unknown evidence ids: {unknown}")

        cited_values = []
        for c in cites:
            ev = self.evidence[c]
            val = ev.get("value")
            if isinstance(val, (int, float)):
                cited_values.append((float(val), ev.get("unit", "none")))

        for num, decimals in _extract_numbers(sentence):
            if not _number_allowed(num, decimals, cited_values):
                return ValidationFailure(
                    index, sentence,
                    f"number {num} not derivable from cited evidence via unit conversions",
                )

        for tok in _TOKEN_RE.findall(sentence):
            if tok not in self.ring_tokens:
                return ValidationFailure(index, sentence, f"out-of-ring account token {tok}")

        mentioned_banks: set[str] = set()
        for m in _BANK_PHRASE_RE.finditer(sentence):
            for ch in re.findall(r"[A-F]", m.group(1)):
                mentioned_banks.add(ch)
        for m in _BANK_SINGLE_RE.finditer(sentence):
            mentioned_banks.add(m.group(1))
        out_banks = mentioned_banks - self.ring_banks
        if out_banks:
            return ValidationFailure(index, sentence, f"out-of-ring bank mentions: {sorted(out_banks)}")

        return None

    def validate(self, sentences: list[dict[str, Any]]) -> ValidationResult:
        failures = []
        for i, s in enumerate(sentences):
            failure = self.validate_sentence(
                s.get("sentence", ""), list(s.get("cites", [])), index=i
            )
            if failure is not None:
                failures.append(failure)
        return ValidationResult(ok=not failures, failures=failures)
