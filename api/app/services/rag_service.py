"""RAG service: FAISS similar-closed-case retrieval + live index updates."""

from __future__ import annotations

import threading
from typing import Any

from ml.explainability.rag import ClosedCase, RagIndex, build_default_index

_lock = threading.Lock()
_index: RagIndex | None = None


def get_index() -> RagIndex:
    global _index
    with _lock:
        if _index is None:
            _index = build_default_index()
        return _index


def add_decision_case(case: ClosedCase) -> None:
    get_index().add_live_decision_case(case)


def narrate_for_reasons(
    reasons: list[dict[str, Any]], ring_banks: set[str], ring_tokens: set[str]
):
    """Grounded narrative for a ring (LLM with automatic template fallback)."""
    from app import schemas_generated as C
    from ml.explainability.narrator import narrate

    payload = narrate(reasons, ring_banks, ring_tokens)
    return C.Narrative(**payload)


def similar_cases_for_ring(
    ring_summary: str,
    topology: str,
    reason_types: list[str],
    banks_spanned: int,
    member_count: int,
    top_k: int = 3,
) -> list[tuple[ClosedCase, float]]:
    query = " ".join(
        [
            topology.replace("_", " "),
            ring_summary,
            " ".join(t.replace("_", " ") for t in reason_types),
            f"{banks_spanned} banks",
            f"{member_count} members",
        ]
    )
    return get_index().search(query, top_k=top_k)
