"""FAISS RAG similar-closed-case store.

* Embeddings: ``sentence-transformers/all-MiniLM-L6-v2`` when the model can be
  loaded (384-dim); otherwise a deterministic hashing embedder producing the
  same 384-dim space so the whole pipeline boots offline (zero credentials).
* Index: ``faiss.IndexFlatIP`` over L2-normalised vectors (inner product =
  cosine similarity).
* Corpus: 220 synthetic closed cases — 120 ``confirmed_mule``, 80
  ``false_positive``, 20 ``escalated_pending`` (false positives are never
  hidden). The index updates live when analysts submit new decisions.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

import faiss
import numpy as np

EMBED_DIM = 384

TOPOLOGIES = ["chain", "fan_out", "fan_in", "gather_scatter", "scatter_gather", "cycle", "stack", "mixed"]

_LABEL_PLAN = [("confirmed_mule", 120), ("false_positive", 80), ("escalated_pending", 20)]

_REASON_POOL = [
    "RAPID_PASS_THROUGH", "AMOUNT_SPLITTING", "NEW_PAYEE_BURST", "FAN_IN_FAN_OUT",
    "ROUND_AMOUNT", "SHARED_DEVICE_CROSS_BANK", "DORMANT_REACTIVATION",
    "CASH_OUT_TERMINAL", "RING_TOPOLOGY_MATCH",
]

_STOPWORDS = set("the a an of to and in for with on at by is was were be been it its this that from or".split())


class HashingEmbedder:
    """Deterministic 384-dim hashed n-gram embedding, L2-normalised.

    Used as the offline fallback for sentence-transformers; the same text
    always maps to the same vector, so retrieval is reproducible in CI.
    """

    def __init__(self, dim: int = EMBED_DIM, seed: int = 17):
        self.dim = dim
        self.seed = seed

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            for tok in tokens:
                h = hashlib.blake2b(f"{self.seed}:{tok}".encode(), digest_size=8).digest()
                idx = int.from_bytes(h[:4], "little") % self.dim
                sign = 1.0 if h[4] % 2 == 0 else -1.0
                out[i, idx] += sign
                for k in range(len(tok) - 2):  # char trigrams
                    tri = tok[k : k + 3]
                    h2 = hashlib.blake2b(f"{self.seed}:tri:{tri}".encode(), digest_size=8).digest()
                    j = int.from_bytes(h2[:4], "little") % self.dim
                    out[i, j] += 0.5 if h2[4] % 2 == 0 else -0.5
            norm = float(np.linalg.norm(out[i]))
            if norm > 0:
                out[i] /= norm
        return out


class SentenceTransformerEmbedder:
    """Thin wrapper around sentence-transformers/all-MiniLM-L6-v2."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer  # type: ignore

        self.model = SentenceTransformer(model_name)

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = self.model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(vecs, dtype=np.float32)


def build_embedder() -> tuple[object, str]:
    """Try sentence-transformers; fall back to the deterministic hashing embedder."""
    try:
        emb = SentenceTransformerEmbedder()
        return emb, "sentence-transformers/all-MiniLM-L6-v2"
    except Exception:
        return HashingEmbedder(), "hashing-fallback-384d"


@dataclass
class ClosedCase:
    case_id: str
    ring_id: str
    label: str
    outcome_action: str
    decided_by: str
    decided_at: str
    reason_text: str
    ring_risk: int
    banks_spanned: int
    member_count: int
    total_flow_paise: int
    topology: str
    shape_summary: str
    top_reason_types: list[str]
    created_at: str
    shape_nodes: list[dict[str, Any]] = field(default_factory=list)
    shape_edges: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "ring_id": self.ring_id,
            "label": self.label,
            "outcome_action": self.outcome_action,
            "decided_by": self.decided_by,
            "decided_at": self.decided_at,
            "reason_text": self.reason_text,
            "ring_risk": self.ring_risk,
            "banks_spanned": self.banks_spanned,
            "member_count": self.member_count,
            "total_flow_paise": self.total_flow_paise,
            "topology": self.topology,
            "shape_summary": self.shape_summary,
            "top_reason_types": self.top_reason_types,
            "created_at": self.created_at,
        }

    def similarity_text(self) -> str:
        return " ".join(
            [
                self.label.replace("_", " "),
                self.topology.replace("_", " "),
                self.shape_summary,
                self.reason_text,
                " ".join(t.replace("_", " ") for t in self.top_reason_types),
                f"{self.banks_spanned} banks",
                f"{self.member_count} members",
            ]
        )


def _shape_for(topology: str, member_count: int, banks: list[str], rng: np.random.Generator):
    nodes = []
    for i in range(member_count):
        role = "relay"
        if i == 0:
            role = "entry"
        elif i == member_count - 1:
            role = "cash_out"
        elif rng.random() < 0.3:
            role = "branch"
        nodes.append({"id": f"n{i}", "bank_id": banks[i % len(banks)], "role": role})
    edges = []
    if topology == "fan_out":
        edges = [{"source": "n0", "target": f"n{i}", "is_cross_bank": i % 2 == 1} for i in range(1, member_count)]
    elif topology in ("gather_scatter", "scatter_gather"):
        hub = member_count // 2
        edges = [{"source": f"n{i}", "target": f"n{hub}", "is_cross_bank": i % 2 == 0} for i in range(hub)]
        edges += [{"source": f"n{hub}", "target": f"n{i}", "is_cross_bank": i % 2 == 1} for i in range(hub + 1, member_count)]
    elif topology == "cycle":
        edges = [{"source": f"n{i}", "target": f"n{(i + 1) % member_count}", "is_cross_bank": i % 2 == 0} for i in range(member_count)]
    else:  # chain / stack / mixed / fan_in
        edges = [{"source": f"n{i}", "target": f"n{i + 1}", "is_cross_bank": i % 2 == 0} for i in range(member_count - 1)]
    return nodes, edges


def generate_case_corpus(seed: int = 20261209) -> list[ClosedCase]:
    """Deterministic 220-case corpus: 120 confirmed_mule, 80 false_positive, 20 escalated_pending."""
    rng = np.random.default_rng(seed)
    cases: list[ClosedCase] = []
    bank_universe = ["A", "B", "C", "D"]

    narratives = {
        "confirmed_mule": [
            "Rapid pass-through chain with near-intact forwarding and a shared device across two banks; banks confirmed the accounts were mules.",
            "Scatter-gather cycle cashed out within the hour; terminal branch withdrawals matched known mule playbooks. Confirmed after MLAT response.",
            "Fan-out from a single compromised account into newly opened payees, all dormant-reactivated the same week. Confirmed mule network.",
            "Amount-splitting across three relays with round pricing and a cross-bank shared device fingerprint. Confirmed by bank fraud ops.",
        ],
        "false_positive": [
            "Family settlement cluster during a festival: round amounts but long dwell times, no cash-out terminal, benign device patterns. Dismissed.",
            "Salary disbursement fan-out from a corporate account; new payees are genuine employees onboarding. Dismissed as false positive.",
            "Merchant settlement ring with dense fan-in; velocity high but pass-through ratio well below mule range and no cross-bank device links. Dismissed.",
            "Wedding cash pool with gather-scatter shape; all members known to each other and verified by the branch. Dismissed.",
        ],
        "escalated_pending": [
            "Pass-through chain with shared device, but one member is a salary account awaiting confirmation from the holding bank. Escalated to the task force.",
            "Cross-bank cycle looks synthetic; awaiting device telemetry from the second bank before deciding. Escalated.",
            "High-risk fan-out with cash-out terminal, under joint review with the remittance partner. Escalated pending.",
        ],
    }
    actions = {
        "confirmed_mule": "freeze_account",
        "false_positive": "dismiss_alert",
        "escalated_pending": "escalate_to_team",
    }

    idx = 0
    for label, count in _LABEL_PLAN:
        for k in range(count):
            topology = TOPOLOGIES[(idx + k) % len(TOPOLOGIES)]
            member_count = int(rng.integers(3, 8))
            banks = list(rng.choice(bank_universe, size=int(rng.integers(1, 5)), replace=False))
            ring_risk = int(rng.integers(45, 98)) if label != "false_positive" else int(rng.integers(40, 85))
            flow = int(rng.integers(30_000_00, 900_000_00))
            reason_text = narratives[label][k % len(narratives[label])]
            top_reasons = list(rng.choice(_REASON_POOL, size=int(rng.integers(2, 5)), replace=False))
            case_id = f"case_{hashlib.sha256(f'case:{idx}:{seed}'.encode()).hexdigest()[:12]}"
            ring_id = f"ring_{hashlib.sha256(f'caserings:{idx}:{seed}'.encode()).hexdigest()[:12]}"
            shape_nodes, shape_edges = _shape_for(topology, member_count, banks, rng)
            shape_summary = (
                f"{topology.replace('_', ' ')}: {member_count} accounts across {len(banks)} bank(s); "
                f"risk {ring_risk}, flow Rs.{flow / 100 / 100_000:.1f}L."
            )
            cases.append(
                ClosedCase(
                    case_id=case_id,
                    ring_id=ring_id,
                    label=label,
                    outcome_action=actions[label],
                    decided_by=["analyst_priya", "lead_arun", "analyst_meera", "evaluator_kabir"][idx % 4],
                    decided_at="2026-11-15T10:00:00Z",
                    reason_text=reason_text,
                    ring_risk=ring_risk,
                    banks_spanned=len(banks),
                    member_count=member_count,
                    total_flow_paise=flow,
                    topology=topology,
                    shape_summary=shape_summary,
                    top_reason_types=[str(t) for t in top_reasons],
                    created_at="2026-11-15T10:00:00Z",
                    shape_nodes=shape_nodes,
                    shape_edges=shape_edges,
                )
            )
            idx += 1

    assert len(cases) == 220
    return cases


class RagIndex:
    """FAISS IndexFlatIP store with live updates."""

    def __init__(self, embedder: object | None = None, embedder_name: str | None = None):
        self.embedder, name = build_embedder() if embedder is None else (embedder, embedder_name or "custom")
        self.embedder_name = name
        self.index = faiss.IndexFlatIP(EMBED_DIM)
        self.cases: list[ClosedCase] = []
        self._ids: list[str] = []

    def add_cases(self, cases: list[ClosedCase]) -> None:
        if not cases:
            return
        vecs = self.embedder.encode([c.similarity_text() for c in cases])
        faiss.normalize_L2(vecs)
        self.index.add(vecs)
        self.cases.extend(cases)
        self._ids.extend([c.case_id for c in cases])

    def add_live_decision_case(self, case: ClosedCase) -> None:
        """Update the index live when analysts submit new decisions."""
        self.add_cases([case])

    def search(self, query_text: str, top_k: int = 3, exclude_case_ids: set[str] | None = None) -> list[tuple[ClosedCase, float]]:
        if self.index.ntotal == 0:
            return []
        exclude_case_ids = exclude_case_ids or set()
        vec = self.embedder.encode([query_text])
        faiss.normalize_L2(vec)
        k = min(self.index.ntotal, top_k + len(exclude_case_ids) + 3)
        scores, idxs = self.index.search(vec, k)
        out: list[tuple[ClosedCase, float]] = []
        for score, i in zip(scores[0], idxs[0]):
            if i < 0 or i >= len(self.cases):
                continue
            case = self.cases[int(i)]
            if case.case_id in exclude_case_ids:
                continue
            out.append((case, float(score)))
            if len(out) >= top_k:
                break
        return out

    def label_counts(self) -> dict[str, int]:
        counts = {"confirmed_mule": 0, "false_positive": 0, "escalated_pending": 0}
        for c in self.cases:
            counts[c.label] = counts.get(c.label, 0) + 1
        return counts


def build_default_index(seed: int = 20261209) -> RagIndex:
    idx = RagIndex()
    idx.add_cases(generate_case_corpus(seed=seed))
    return idx
