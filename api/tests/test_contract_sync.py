"""Contract governance: schemas/*.schema.json must stay in sync with openapi.yaml,
and every contract/sample/*.json must validate against its schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "contract"))

from build_openapi import build_openapi  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402

CONTRACT = ROOT / "contract"
SAMPLES = CONTRACT / "sample"
SCHEMAS = CONTRACT / "schemas"


def test_openapi_matches_schema_sources():
    committed = yaml.safe_load((CONTRACT / "openapi.yaml").read_text())
    regenerated = build_openapi()
    assert committed == regenerated, (
        "contract/openapi.yaml drifted from contract/schemas — run python contract/build_openapi.py"
    )


def test_openapi_is_valid_31():
    from openapi_spec_validator import validate

    doc = yaml.safe_load((CONTRACT / "openapi.yaml").read_text())
    validate(doc)
    assert doc["openapi"] == "3.1.0"
    assert len(doc["paths"]) == 14


@pytest.mark.parametrize(
    "sample_name,schema_name",
    [
        ("health.json", "health.schema.json"),
        ("error.json", "error.schema.json"),
        ("ring.json", "ring.schema.json"),
        ("ring_detail.json", "ring_detail.schema.json"),
        ("lens.json", "lens.schema.json"),
        ("account.json", "account.schema.json"),
        ("decision_request.json", "decision_create.schema.json"),
        ("decision.json", "decision.schema.json"),
        ("cases.json", "case_list.schema.json"),
        ("similar.json", "similar_case_list.schema.json"),
        ("metrics.json", "metrics.schema.json"),
        ("inject_ring_request.json", "sim.schema.json"),
        ("inject_ring_response.json", "sim.schema.json"),
        ("poison_request.json", "sim.schema.json"),
        ("poison_response.json", "sim.schema.json"),
        ("ground_truth.json", "ground_truth.schema.json"),
        ("stream_event.json", "stream_event.schema.json"),
    ],
)
def test_sample_validates_against_schema(sample_name, schema_name):
    sample = json.loads((SAMPLES / sample_name).read_text())
    schema = json.loads((SCHEMAS / schema_name).read_text())

    if "$defs" in schema and "type" not in schema:
        # sample files map onto specific $defs of the sim schema
        mapping = {
            "inject_ring_request.json": "InjectRingRequest",
            "inject_ring_response.json": "InjectRingResponse",
            "poison_request.json": "PoisonRequest",
            "poison_response.json": "PoisonResponse",
        }
        schema = schema["$defs"][mapping[sample_name]]

    store = {f.name: json.loads(f.read_text()) for f in SCHEMAS.glob("*.schema.json")}
    inlined = _inline_refs(schema, store, schema)

    validator = Draft202012Validator(inlined)
    errors = sorted(validator.iter_errors(sample), key=lambda e: list(e.path))
    assert not errors, f"{sample_name}: {[e.message for e in errors]}"


def _resolve_pointer(doc: dict, pointer: str):
    node = doc
    for part in [p for p in pointer.split("/") if p]:
        node = node[part]
    return node


def _inline_refs(node, store: dict, root: dict, seen: tuple = ()):
    """Recursively inline $ref targets so jsonschema needs no remote resolution."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref.startswith("#/"):
                target = _resolve_pointer(root, ref[1:])
                return _inline_refs(target, store, root, seen)
            file_part, _, pointer = ref.partition("#")
            doc = store.get(file_part) or store.get(file_part.split("/")[-1])
            if doc is None:
                raise KeyError(ref)
            target = _resolve_pointer(doc, pointer) if pointer else doc
            key = (file_part, pointer)
            if key in seen:
                # break cycles by returning a permissive schema
                return {}
            return _inline_refs(target, store, doc, seen + (key,))
        return {k: _inline_refs(v, store, root, seen) for k, v in node.items()}
    if isinstance(node, list):
        return [_inline_refs(v, store, root, seen) for v in node]
    return node
