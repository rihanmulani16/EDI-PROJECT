# FraudMesh Contract — Change Log

The `contract/` directory is the **frozen Single Source of Truth** for the FraudMesh platform.
All backend Pydantic v2 models (`api/app/schemas_generated.py`) and frontend TypeScript types
(`web/src/types/api.generated.ts`) are generated from `contract/openapi.yaml`. No application
code may invent, rename, or extend contract fields without a recorded change here.

## Contract rules (inherited from `FRAUDMESH_MASTER_AGENT_SPEC.md`)

1. All monetary amounts are **integer paise** (`1 INR = 100 paise`). Field suffix: `_paise`.
2. All wall-clock timestamps are **ISO-8601 UTC** with a trailing `Z` (`2026-12-09T10:00:00Z`).
   Numeric event times inside linkage records use `ts_epoch` (integer Unix seconds, UTC).
3. Enum values are exact and case-sensitive as defined in `contract/schemas/enums.schema.json`
   and mirrored in `contract/openapi.yaml` components.
4. Human-in-the-loop only: the platform never auto-blocks. Every decision requires a
   `reason` of **>= 10 characters** and is written to an append-only `decisions` table.

---

## v1.0.0 — 2026-12-09 — Initial frozen contract

- OpenAPI **3.1.0** description with **14 endpoints**:
  `GET /api/health`, `GET /api/rings`, `GET /api/rings/{ring_id}`, `GET /api/rings/{ring_id}/lens`,
  `GET /api/accounts/{token}`, `GET /api/rings/{ring_id}/similar`, `POST /api/rings/{ring_id}/decision`,
  `GET /api/decisions`, `GET /api/cases`, `GET /api/metrics`, `GET /api/stream/rings`,
  `POST /api/sim/inject-ring`, `POST /api/sim/poison`, `GET /api/sim/ground-truth/{ring_id}`.
- JSON Schemas (Draft 2020-12) under `contract/schemas/`:
  `enums`, `common`, `health`, `error`, `risk_components`, `ring_member`, `ring_edge`, `transaction`,
  `reason`, `narrative`, `ring`, `ring_detail`, `lens`, `account`, `decision`, `case`, `similar_case`,
  `metrics`, `sim`, `ground_truth`, `stream_event`.
- `ring_risk` is a 0–100 integer derived from six `risk_components` (each 0–1) with fixed weights:
  `pass_through 0.25`, `velocity 0.20`, `cross_bank_spread 0.20`, `amount_concentration 0.15`,
  `device_correlation 0.10`, `topology_match 0.10`.
- Fixed 9-value `ReasonType` taxonomy and 5-value `UPIChannel` taxonomy.
- RBAC contract: `X-FraudMesh-Role: analyst | lead | evaluator`; evaluator-only simulation
  endpoints additionally require `X-Evaluator-Token` matching the server's `EVALUATOR_TOKEN`.
  `DEMO_READ_ONLY=true` makes all write endpoints return structured HTTP 403.
- `ExternalCounterpartyStub` (in `lens` and `account` payloads) marks privacy-redacted
  cross-bank counterparties: `privacy_redacted: true`, no internal transaction/SHAP detail.
- Canonical sample payloads live in `contract/sample/`; CI validates every sample against its
  schema and asserts `contract/schemas/*.schema.json` stays byte-equivalent to the matching
  `components.schemas` definitions in `contract/openapi.yaml` (contract-sync governance test).

### Decisions locked in v1.0.0

- `DecisionAction` = `freeze_account | escalate_to_team | dismiss_alert` (analyst's action).
- `CaseLabel` = `confirmed_mule | false_positive | escalated_pending` (derived outcome labels;
  mapping: freeze→confirmed_mule, escalate→escalated_pending, dismiss→false_positive).
- `RingStatus` = `open | in_review | confirmed_mule | false_positive | escalated_pending`.
- Federation link registry records carry **only** pseudonymous tokens and coarse buckets:
  `{token_u, token_v, bank_u, bank_v, amount_bucket, ts_epoch, channel, local_risk_u, local_risk_v, hashed_device_id}`.
  Raw PII never crosses bank boundaries (enforced by `ml/tests/test_psi_linkage_no_raw_pii.py`).
