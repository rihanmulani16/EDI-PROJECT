"""Contract assembly tool for FraudMesh.

The JSON Schema files under ``contract/schemas/`` (Draft 2020-12) are the canonical
payload definitions. This module deterministically assembles the frozen
``contract/openapi.yaml`` (OpenAPI 3.1.0) from those files: every schema becomes a
component, internal ``$ref``s are rewritten to component references, and the 14 API
paths are attached with their parameters, RBAC headers and response envelopes.

``api/tests/test_contract_sync.py`` imports :func:`build_openapi` and asserts the
committed ``openapi.yaml`` matches byte-for-byte semantics (YAML-equal), so the two
artifacts can never drift.

Usage:
    python contract/build_openapi.py            # rewrites contract/openapi.yaml
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

CONTRACT_DIR = Path(__file__).resolve().parent
SCHEMAS_DIR = CONTRACT_DIR / "schemas"
OPENAPI_PATH = CONTRACT_DIR / "openapi.yaml"

# schema file -> component name (files without "$defs" map 1:1)
FILE_COMPONENTS: dict[str, str] = {
    "health.schema.json": "HealthStatus",
    "error.schema.json": "Error",
    "risk_components.schema.json": "RiskComponents",
    "ring_member.schema.json": "RingMember",
    "ring_edge.schema.json": "RingEdge",
    "lens_edge.schema.json": "LensEdge",
    "transaction.schema.json": "Transaction",
    "evidence.schema.json": "EvidenceItem",
    "reason.schema.json": "Reason",
    "narrative.schema.json": "Narrative",
    "ring.schema.json": "Ring",
    "ring_detail.schema.json": "RingDetail",
    "ring_list.schema.json": "RingList",
    "external_stub.schema.json": "ExternalCounterpartyStub",
    "lens.schema.json": "RingLens",
    "account.schema.json": "AccountProfile",
    "decision.schema.json": "Decision",
    "decision_create.schema.json": "DecisionCreate",
    "decision_list.schema.json": "DecisionList",
    "case.schema.json": "ClosedCase",
    "case_list.schema.json": "CaseList",
    "similar_case.schema.json": "SimilarCaseResult",
    "similar_case_list.schema.json": "SimilarCaseList",
    "metrics.schema.json": "EvaluationMetrics",
    "ground_truth.schema.json": "GroundTruthRing",
    "stream_event.schema.json": "StreamEvent",
}

# common.schema.json $defs -> component names
COMMON_DEFS: dict[str, str] = {
    "paise": "Paise",
    "paise_signed": "PaiseSigned",
    "iso_utc": "IsoUtc",
    "ts_epoch": "TsEpoch",
    "account_token": "AccountToken",
    "ring_id": "RingId",
    "edge_id": "EdgeId",
    "tx_id": "TxId",
    "case_id": "CaseId",
    "decision_id": "DecisionId",
    "reason_id": "ReasonId",
    "evidence_id": "EvidenceId",
    "risk_score_0_1": "RiskScore01",
    "ring_risk": "RingRisk",
    "probability_0_1": "Probability01",
}

# sim.schema.json $defs -> component names
SIM_DEFS: dict[str, str] = {
    "InjectRingRequest": "InjectRingRequest",
    "InjectRingResponse": "InjectRingResponse",
    "PoisonRequest": "PoisonRequest",
    "PoisonResponse": "PoisonResponse",
}

# metrics.schema.json $defs -> component names
METRICS_DEFS: dict[str, str] = {"mean_std": "MeanStd"}

_PRIMITIVE_REF = re.compile(r"^common\.schema\.json#/\$defs/([a-z_0-9]+)$")
_SIM_REF = re.compile(r"^(?:sim\.schema\.json)?#/\$defs/(InjectRingRequest|InjectRingResponse|PoisonRequest|PoisonResponse)$")
_METRICS_REF = re.compile(r"^(?:metrics\.schema\.json)?#/\$defs/(mean_std)$")
_FILE_REF = re.compile(r"^([a-z_]+)\.schema\.json$")


def _rewrite_ref(ref: str) -> str:
    m = _PRIMITIVE_REF.match(ref)
    if m:
        return f"#/components/schemas/{COMMON_DEFS[m.group(1)]}"
    m = _SIM_REF.match(ref)
    if m:
        return f"#/components/schemas/{SIM_DEFS[m.group(1)]}"
    m = _METRICS_REF.match(ref)
    if m:
        return f"#/components/schemas/{METRICS_DEFS[m.group(1)]}"
    m = _FILE_REF.match(ref)
    if m:
        fname = f"{m.group(1)}.schema.json"
        return f"#/components/schemas/{FILE_COMPONENTS[fname]}"
    if ref.startswith("#/"):
        return ref
    raise ValueError(f"Unmapped $ref: {ref}")


def _strip_doc_keys(node: Any) -> Any:
    """Remove JSON-Schema bookkeeping keys that OpenAPI components don't carry."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k in ("$schema", "$id"):
                continue
            if k == "$ref":
                out[k] = _rewrite_ref(v)
            elif k == "$defs":
                continue
            else:
                out[k] = _strip_doc_keys(v)
        return out
    if isinstance(node, list):
        return [_strip_doc_keys(v) for v in node]
    return node


def _load_schema(fname: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / fname).read_text())


def _component_from_file(fname: str) -> tuple[str, dict[str, Any]]:
    raw = _load_schema(fname)
    body = _strip_doc_keys(raw)
    return FILE_COMPONENTS[fname], body


def load_components() -> dict[str, dict[str, Any]]:
    """Return the full components.schemas mapping derived from contract/schemas."""
    comps: dict[str, dict[str, Any]] = {}

    # primitives from common.schema.json
    common = _load_schema("common.schema.json")
    for def_name, comp_name in COMMON_DEFS.items():
        comps[comp_name] = _strip_doc_keys(copy.deepcopy(common["$defs"][def_name]))

    # payload schemas
    for fname in FILE_COMPONENTS:
        name, body = _component_from_file(fname)
        comps[name] = body

    # nested $defs
    sim = _load_schema("sim.schema.json")
    for def_name, comp_name in SIM_DEFS.items():
        comps[comp_name] = _strip_doc_keys(copy.deepcopy(sim["$defs"][def_name]))
    metrics = _load_schema("metrics.schema.json")
    for def_name, comp_name in METRICS_DEFS.items():
        comps[comp_name] = _strip_doc_keys(copy.deepcopy(metrics["$defs"][def_name]))

    return comps


def _ref(name: str) -> dict[str, str]:
    return {"$ref": f"#/components/schemas/{name}"}


def _error_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {"application/json": {"schema": _ref("Error")}},
    }


def _json_response(name: str, description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {"application/json": {"schema": _ref(name)}},
    }


def _param(name: str, location: str, schema: dict[str, Any], description: str, required: bool = False) -> dict[str, Any]:
    p: dict[str, Any] = {
        "name": name,
        "in": location,
        "required": required,
        "schema": schema,
        "description": description,
    }
    return p


def _role_header(required: bool = False) -> dict[str, Any]:
    return _param(
        "X-FraudMesh-Role",
        "header",
        {"type": "string", "enum": ["analyst", "lead", "evaluator"]},
        "RBAC role of the caller.",
        required,
    )


def _evaluator_token_header() -> dict[str, Any]:
    return _param(
        "X-Evaluator-Token",
        "header",
        {"type": "string"},
        "Evaluator token matching the server EVALUATOR_TOKEN (required for /api/sim/* and ground truth).",
        True,
    )


def _actor_header() -> dict[str, Any]:
    return _param(
        "X-FraudMesh-Actor",
        "header",
        {"type": "string", "maxLength": 64},
        "Analyst identifier recorded in the immutable audit trail.",
        False,
    )


def build_paths() -> dict[str, Any]:
    read_only_note = " Returns HTTP 403 when DEMO_READ_ONLY=true."
    paths: dict[str, Any] = {}

    paths["/api/health"] = {
        "get": {
            "operationId": "get_health",
            "summary": "Service health and corpus stats",
            "tags": ["system"],
            "responses": {
                "200": _json_response("HealthStatus", "Service is healthy."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/rings"] = {
        "get": {
            "operationId": "list_rings",
            "summary": "Ranked ring queue",
            "description": "Ranked cross-institution mule-ring candidates. Cross-institution rings (banks_spanned >= 2) are ranked first, then by ring_risk descending.",
            "tags": ["rings"],
            "parameters": [
                _param("bank", "query", {"type": "string", "pattern": "^[A-F]$"}, "Only rings containing this bank."),
                _param("risk_band", "query", {"type": "string", "enum": ["low", "medium", "high", "critical"]}, "Filter by risk band."),
                _param("status", "query", {"type": "string", "enum": ["open", "in_review", "confirmed_mule", "false_positive", "escalated_pending"]}, "Filter by triage status."),
                _param("min_paise", "query", {"type": "integer", "minimum": 0}, "Minimum total flow in paise."),
                _param("cross_bank_only", "query", {"type": "boolean"}, "Only cross-institution rings."),
                _param("limit", "query", {"type": "integer", "minimum": 1, "maximum": 200, "default": 50}, "Page size."),
                _param("offset", "query", {"type": "integer", "minimum": 0, "default": 0}, "Page offset."),
                _param("sort", "query", {"type": "string", "enum": ["ring_risk_desc", "total_flow_desc", "recent"], "default": "ring_risk_desc"}, "Sort order."),
            ],
            "responses": {
                "200": _json_response("RingList", "Ranked ring queue."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/rings/{ring_id}"] = {
        "get": {
            "operationId": "get_ring",
            "summary": "Full federation-view ring detail",
            "tags": ["rings"],
            "parameters": [
                _param("ring_id", "path", _ref("RingId"), "Ring identifier.", True),
            ],
            "responses": {
                "200": _json_response("RingDetail", "Ring with members, edges, transactions, reasons, narrative and decision history."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/rings/{ring_id}/lens"] = {
        "get": {
            "operationId": "get_ring_lens",
            "summary": "Privacy-preserving single-bank lens of a ring",
            "description": "When view=bank, external accounts become ExternalCounterpartyStub nodes (privacy_redacted=true), external-to-external edges are hidden, and fragmented_components_count plus a banner describe the fragmentation.",
            "tags": ["rings"],
            "parameters": [
                _param("ring_id", "path", _ref("RingId"), "Ring identifier.", True),
                _param("bank", "query", {"type": "string", "pattern": "^[A-F]$"}, "Perspective bank.", True),
                _param("view", "query", {"type": "string", "enum": ["bank", "federation"], "default": "bank"}, "Lens mode; federation view requires role lead or evaluator."),
            ],
            "responses": {
                "200": _json_response("RingLens", "Lens payload."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/accounts/{token}"] = {
        "get": {
            "operationId": "get_account",
            "summary": "Pseudonymous account profile",
            "description": "With perspective_bank different from the account's home bank, SHAP detail and internal transactions are redacted and external counterparties become stubs.",
            "tags": ["accounts"],
            "parameters": [
                _param("token", "path", _ref("AccountToken"), "Pseudonymous account token.", True),
                _param("perspective_bank", "query", {"type": "string", "pattern": "^[A-F]$"}, "Viewer's bank; defaults to the account's home bank."),
            ],
            "responses": {
                "200": _json_response("AccountProfile", "Account profile (possibly privacy-redacted)."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/rings/{ring_id}/similar"] = {
        "get": {
            "operationId": "get_similar_cases",
            "summary": "FAISS RAG similar closed cases",
            "description": "Top-k closed cases from the FAISS IndexFlatIP store (sentence-transformers/all-MiniLM-L6-v2 embeddings with deterministic offline fallback). Includes false positives.",
            "tags": ["rings", "cases"],
            "parameters": [
                _param("ring_id", "path", _ref("RingId"), "Ring identifier.", True),
                _param("top_k", "query", {"type": "integer", "minimum": 1, "maximum": 10, "default": 3}, "Number of neighbours."),
            ],
            "responses": {
                "200": _json_response("SimilarCaseList", "Similar closed cases."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/rings/{ring_id}/decision"] = {
        "post": {
            "operationId": "create_decision",
            "summary": "Record a human decision (append-only)",
            "description": "Human-in-the-loop only. reason must be at least 10 characters. Stored in an immutable audit table; DB triggers reject UPDATE/DELETE." + read_only_note,
            "tags": ["decisions"],
            "parameters": [
                _param("ring_id", "path", _ref("RingId"), "Ring identifier.", True),
                _role_header(),
                _actor_header(),
            ],
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": _ref("DecisionCreate")}},
            },
            "responses": {
                "201": _json_response("Decision", "Decision recorded."),
                "403": _error_response("Read-only demo mode or invalid role."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/decisions"] = {
        "get": {
            "operationId": "list_decisions",
            "summary": "Immutable decision audit log",
            "tags": ["decisions"],
            "parameters": [
                _param("ring_id", "query", _ref("RingId"), "Filter by ring."),
                _param("limit", "query", {"type": "integer", "minimum": 1, "maximum": 200, "default": 50}, "Page size."),
            ],
            "responses": {
                "200": _json_response("DecisionList", "Decision log."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/cases"] = {
        "get": {
            "operationId": "list_cases",
            "summary": "Closed-case repository",
            "description": "Searchable closed cases. Label counts are always exposed: false positives are never hidden.",
            "tags": ["cases"],
            "parameters": [
                _param("label", "query", {"type": "string", "enum": ["confirmed_mule", "false_positive", "escalated_pending"]}, "Filter by outcome label."),
                _param("q", "query", {"type": "string", "maxLength": 120}, "Free-text search over reason_text and shape_summary."),
                _param("limit", "query", {"type": "integer", "minimum": 1, "maximum": 200, "default": 50}, "Page size."),
                _param("offset", "query", {"type": "integer", "minimum": 0, "default": 0}, "Page offset."),
            ],
            "responses": {
                "200": _json_response("CaseList", "Closed cases."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/metrics"] = {
        "get": {
            "operationId": "get_metrics",
            "summary": "Evaluation metrics (3-arm, poisoning, DP sweep, discovery quality)",
            "tags": ["system"],
            "responses": {
                "200": _json_response("EvaluationMetrics", "metrics.json payload."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/stream/rings"] = {
        "get": {
            "operationId": "stream_rings",
            "summary": "Live ring stream (SSE)",
            "description": "text/event-stream with X-Accel-Buffering: no, Cache-Control: no-cache, no-transform, Connection: keep-alive and periodic keepalive frames.",
            "tags": ["stream"],
            "responses": {
                "200": {
                    "description": "SSE stream of StreamEvent objects.",
                    "content": {
                        "text/event-stream": {
                            "schema": _ref("StreamEvent"),
                        }
                    },
                    "headers": {
                        "X-Accel-Buffering": {"schema": {"type": "string", "const": "no"}},
                        "Cache-Control": {"schema": {"type": "string", "const": "no-cache, no-transform"}},
                        "Connection": {"schema": {"type": "string", "const": "keep-alive"}},
                    },
                },
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    sim_write_note = "Evaluator only: requires X-FraudMesh-Role: evaluator and a matching X-Evaluator-Token." + read_only_note

    paths["/api/sim/inject-ring"] = {
        "post": {
            "operationId": "sim_inject_ring",
            "summary": "Inject a labelled synthetic mule ring (live simulation)",
            "description": sim_write_note,
            "tags": ["sim"],
            "parameters": [_role_header(True), _evaluator_token_header()],
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": _ref("InjectRingRequest")}},
            },
            "responses": {
                "202": _json_response("InjectRingResponse", "Injection accepted; the ring appears on the SSE stream."),
                "403": _error_response("RBAC or read-only mode failure."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/sim/poison"] = {
        "post": {
            "operationId": "sim_poison",
            "summary": "Arm a malicious-bank poisoning attack",
            "description": sim_write_note,
            "tags": ["sim"],
            "parameters": [_role_header(True), _evaluator_token_header()],
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": _ref("PoisonRequest")}},
            },
            "responses": {
                "200": _json_response("PoisonResponse", "Attack armed; returns live FedAvg vs Trimmed Mean estimates."),
                "403": _error_response("RBAC or read-only mode failure."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    paths["/api/sim/ground-truth/{ring_id}"] = {
        "get": {
            "operationId": "sim_ground_truth",
            "summary": "Ground-truth record for a planted or injected ring",
            "description": "Evaluator only." + read_only_note,
            "tags": ["sim"],
            "parameters": [
                _param("ring_id", "path", _ref("RingId"), "Ring identifier.", True),
                _role_header(True),
                _evaluator_token_header(),
            ],
            "responses": {
                "200": _json_response("GroundTruthRing", "Ground truth."),
                "403": _error_response("RBAC failure."),
                **{"4XX": _error_response("Structured error.")},
            },
        }
    }

    return paths


def build_openapi() -> dict[str, Any]:
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "FraudMesh API",
            "version": "1.0.0",
            "summary": "Privacy-preserving federated graph learning for cross-bank mule detection (UPI).",
            "description": (
                "Frozen contract v1.0.0. All monetary amounts are integer paise (1 INR = 100 paise); "
                "all timestamps are ISO-8601 UTC ending in Z. Human-in-the-loop only: predictions are "
                "recommendations and every decision requires a >= 10 character reason in an append-only audit log."
            ),
            "license": {"name": "Proprietary (research prototype)"},
        },
        "servers": [
            {"url": "http://localhost:8000", "description": "Local docker-compose / dev server"},
            {"url": "https://fraudmesh-api.onrender.com", "description": "Render deployment"},
        ],
        "paths": build_paths(),
        "components": {
            "schemas": load_components(),
            "securitySchemes": {
                "RoleHeader": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-FraudMesh-Role",
                    "description": "RBAC role: analyst | lead | evaluator.",
                },
                "EvaluatorToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-Evaluator-Token",
                    "description": "Shared evaluator secret for simulation endpoints.",
                },
            },
        },
    }


def _to_yaml(obj: Any, indent: int = 0) -> str:
    """Minimal deterministic YAML emitter (block style) for the OpenAPI document."""
    pad = "  " * indent
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        lines = []
        for k, v in obj.items():
            key = str(k)
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{key}:")
                lines.append(_to_yaml(v, indent + 1))
            elif isinstance(v, (dict, list)):
                lines.append(f"{pad}{key}: {'{}' if isinstance(v, dict) else '[]'}")
            else:
                lines.append(f"{pad}{key}: {_scalar(v)}")
        return "\n".join(lines)
    if isinstance(obj, list):
        if not obj:
            return f"{pad}[]"
        lines = []
        for item in obj:
            if isinstance(item, (dict, list)) and item:
                sub = _to_yaml(item, indent + 1)
                sub_lines = sub.split("\n")
                first = sub_lines[0].lstrip()
                lines.append(f"{pad}- {first}")
                lines.extend(sub_lines[1:])
            elif isinstance(item, (dict, list)):
                lines.append(f"{pad}- {'{}' if isinstance(item, dict) else '[]'}")
            else:
                lines.append(f"{pad}- {_scalar(item)}")
        return "\n".join(lines)
    return f"{pad}{_scalar(obj)}"


def _scalar(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s == "":
        return '""'
    needs_quote = (
        s != s.strip()
        or any(ch in s for ch in ":#{}[],&*?|-<>=!%@`\"'")
        or s.lower() in ("true", "false", "null", "yes", "no", "on", "off", "~")
        or s[0] in "0123456789"
    )
    if needs_quote:
        escaped = s.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return s


def main() -> None:
    import yaml  # type: ignore

    doc = build_openapi()
    OPENAPI_PATH.write_text(yaml.safe_dump(doc, sort_keys=False, width=120, allow_unicode=True))
    print(f"wrote {OPENAPI_PATH}")


if __name__ == "__main__":
    main()
