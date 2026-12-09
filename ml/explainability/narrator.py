"""Multi-provider LLM narrator with automatic offline template fallback.

Providers: ``gemini`` / ``anthropic`` / ``openai`` — selected automatically when
the matching API key is present in the environment (or forced via
``FRAUDMESH_LLM_PROVIDER``). Every provider response is parsed as
``{"sentences": [{"sentence": str, "cites": [evidence_id]}]}`` and run through
the Zero-Hallucination Validator; ANY rejection falls back to the
deterministic template narrator.

No provider key exists in offline deployments: the template narrator then
produces the final text and ``fallback_used`` is true. No network call is ever
attempted without a key.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any

from ml.explainability.templates import render_template_narrative
from ml.explainability.validator import ZeroHallucinationValidator

PROMPT_HEADER = (
    "You are a fraud investigation narrator. Output STRICT JSON of the form "
    '{"sentences": [{"sentence": "...", "cites": ["evd_..."]}]}. '
    "Every sentence MUST cite at least one evidence id from the provided list. "
    "Every number in a sentence must be derivable from cited evidence values by "
    "unit conversion only (paise->INR or L or Cr, sec->min or h, ratio->%). "
    "Never mention accounts or banks outside the ring.\n"
)


def _build_prompt(reasons: list[dict[str, Any]], evidence: dict[str, dict[str, Any]],
                  ring_banks: set[str], ring_tokens: set[str]) -> str:
    lines = [PROMPT_HEADER]
    lines.append(f"Ring banks: {sorted(ring_banks)}")
    lines.append("Evidence:")
    for ev in evidence.values():
        lines.append(
            f"  - {ev['evidence_id']}: {ev['metric']} = {ev['value']} ({ev['unit']})"
        )
    lines.append("Reasons:")
    for r in reasons[:5]:
        lines.append(f"  - {r['reason_type']}: {r['headline']}")
    return "\n".join(lines)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in provider response")
    return json.loads(text[start : end + 1])


def _call_gemini(prompt: str, api_key: str) -> str:
    model = os.environ.get("FRAUDMESH_GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read())
    return body["candidates"][0]["content"]["parts"][0]["text"]


def _call_anthropic(prompt: str, api_key: str) -> str:
    url = "https://api.anthropic.com/v1/messages"
    payload = json.dumps(
        {
            "model": os.environ.get("FRAUDMESH_ANTHROPIC_MODEL", "claude-sonnet-4-5"),
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read())
    return body["content"][0]["text"]


def _call_openai(prompt: str, api_key: str) -> str:
    url = "https://api.openai.com/v1/chat/completions"
    payload = json.dumps(
        {
            "model": os.environ.get("FRAUDMESH_OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
    ).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read())
    return body["choices"][0]["message"]["content"]


_PROVIDERS = {
    "gemini": ("GEMINI_API_KEY", _call_gemini, "Gemini — validated"),
    "anthropic": ("ANTHROPIC_API_KEY", _call_anthropic, "Anthropic — validated"),
    "openai": ("OPENAI_API_KEY", _call_openai, "OpenAI — validated"),
}


def select_provider() -> str | None:
    forced = os.environ.get("FRAUDMESH_LLM_PROVIDER", "").strip().lower()
    if forced == "template":
        return None
    if forced in _PROVIDERS and os.environ.get(_PROVIDERS[forced][0]):
        return forced
    for name, (key_env, _, _) in _PROVIDERS.items():
        if os.environ.get(key_env):
            return name
    return None


def narrate(
    reasons: list[dict[str, Any]],
    ring_banks: set[str],
    ring_tokens: set[str],
) -> dict[str, Any]:
    """Produce a validated narrative dict (contract ``Narrative``)."""
    evidence: dict[str, dict[str, Any]] = {}
    for reason in reasons:
        for ev in reason.get("evidence", []):
            evidence[ev["evidence_id"]] = ev

    provider = select_provider()
    if provider is not None:
        key_env, call_fn, label = _PROVIDERS[provider]
        try:
            raw = call_fn(_build_prompt(reasons, evidence, ring_banks, ring_tokens), os.environ[key_env])
            parsed = _extract_json(raw)
            sentences = parsed.get("sentences", [])
            validator = ZeroHallucinationValidator(evidence, ring_banks, ring_tokens)
            result = validator.validate(sentences)
            if result.ok:
                return {
                    "provider": provider,
                    "validated": True,
                    "fallback_used": False,
                    "sentences": [
                        {"sentence": s["sentence"], "cites": list(s["cites"])} for s in sentences
                    ],
                    "attribution_label": label,
                }
        except Exception:
            pass  # fall through to deterministic templates

    return render_template_narrative(reasons, ring_banks, ring_tokens)
