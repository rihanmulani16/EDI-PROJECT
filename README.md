# FraudMesh

**Privacy-Preserving Federated Graph Learning for Cross-Bank Mule Account Detection in UPI using Digital Twin Technology**

FraudMesh detects money-mule *rings* that launder proceeds across banks over UPI, without any bank seeing another
bank's raw data. Four banks federate per-bank GraphSAGE/GATv2 models under differential privacy; a privacy-preserving
PSI linkage stitches cross-bank *tokens* (never raw PII) into a money-trail graph; a flow-pattern ring detector with
Louvain subdivision extracts mule rings; GNNExplainer + SHAP produce structured evidence that a zero-hallucination
narrative validator turns into grounded explanations for human investigators — who decide (the system never
auto-blocks).

---

## Objectives → implementation map

| # | Objective | Where it lives | Verified by |
| --- | --- | --- | --- |
| 1 | Privacy-preserving fraud detection for UPI | ECDH-PSI tokens + amount buckets (`ml/ring_discovery/psi_linkage.py`), Bank Lens redaction (`api/app/routes/rings.py`), no raw PII in contract/API/console | `test_psi_linkage_no_raw_pii`, `test_lens_privacy_redaction` |
| 2 | Cross-bank mule account detection | Flow-pattern ring discovery + Louvain subdivision (`ml/ring_discovery/discovery.py`), 32 real rings recovered in the exported run | `test_ring_discovery_recall`, `data/processed/metrics.json` |
| 3 | Digital Twin of multiple banks | 4-bank synthetic UPI twin (SBI/HDFC/ICICI/PNB, Dirichlet α=0.5, planted rings, cross-bank device fingerprints) with IBM AML/PaySim/IEEE-CIS loaders (`ml/data_prep/`) | `ml/tests`, export provenance |
| 4 | Local GNN training without sharing raw data | PrivateGraphSAGE / PrivateGATv2 with LayerNorm (`ml/models/gnn.py`), per-bank training on local graphs only (`ml/federation/client.py`) | `ml/tests` (41) |
| 5 | Collaborative learning via Federated Learning | Flower-style in-process FedAvg / Krum / MultiKrum / FedTrimmedAvg (`ml/federation/server.py`) + three-arm evaluation | poisoning + three-arm metrics |
| 6 | Secure model updates with Differential Privacy | Two-Tier Opacus DP: head DP-SGD + encoder delta clip/RDP accounting, ε ∈ {1,2,4,8,∞} (`ml/models/dp_engine.py`) | `test_opacus_layernorm_dp_step`, privacy sweep |
| 7 | Explainable predictions via XAI | GNNExplainer + SHAP → 9 ReasonTypes → zero-hallucination narrative validator + FAISS RAG 220 cases (`ml/explainability/`, `api/app/routes/accounts.py`) | `test_validator_rejects_uncited_numbers`, `/api/rings/{id}` evidence |

## Repository map

| Path | What it is |
| --- | --- |
| `contract/` | **Frozen SSOT** — 24 JSON schemas, generated `openapi.yaml` (14 endpoints), 17 sample payloads, `CONTRACT_CHANGES.md` governance |
| `ml/` | Digital twin data prep (synthetic + IBM AML + PaySim + IEEE-CIS loaders), PrivateGraphSAGE/PrivateGATv2 with LayerNorm, Flower FL (FedAvg/Krum/MultiKrum/FedTrimmedAvg) + poisoning simulator, Two-Tier Opacus DP, ring discovery (τ-hop expansion + Louvain), PSI linkage, GNNExplainer/SHAP explainability, RAG (220 cases) + zero-hallucination narrative validator |
| `api/` | FastAPI investigator API (14 endpoints), SQLAlchemy models + append-only `decisions` triggers, SSE live stream, evaluator-only simulation endpoints |
| `web/` | React 18 + Vite + TypeScript investigator console (case-board design system, cytoscape graph, D3 money trail & trust charts) |
| `infra/` | Dockerfiles, nginx, docker-compose |
| `vercel.json` / `render.yaml` / `railway.toml` | Platform deployment descriptors |
| `.github/workflows/ci.yml` | CI: contract sync, ml + api tests, web typecheck/Vitest, Playwright E2E, Lighthouse ≥ 95, Docker builds |
| `data/processed/` | Generated parquet corpus + `metrics.json` (real experiment output) |

## The 14 API endpoints

`GET /api/health` · `GET /api/rings` · `GET /api/rings/{id}` · `GET /api/rings/{id}/lens` ·
`GET /api/rings/{id}/similar` · `GET /api/accounts/{token}` · `POST /api/rings/{id}/decision` ·
`GET /api/decisions` · `GET /api/cases` · `GET /api/metrics` · `GET /api/stream/rings` (SSE) ·
`POST /api/sim/inject-ring` · `POST /api/sim/poison` · `GET /api/sim/ground-truth/{id}`

Security model: `X-FraudMesh-Role` (analyst/lead/evaluator) + `X-Evaluator-Token` (sim endpoints) +
`X-FraudMesh-Actor` (decision attribution). Money is **integer paise**; timestamps are **ISO-8601 UTC `...Z`**.

## Quickstart (local)

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install torch==2.2.2 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt

# generate the evaluation corpus (real FL/DP runs — full run takes several minutes)
python -m ml.export_parquet --quick           # fast smoke corpus
python -m ml.export_parquet                   # full experiment (recommended)

# API (seeds data/processed into SQLite on first boot)
cd api && uvicorn app.main:create_app --factory --port 8000

# console (proxies /api to the API server)
cd web && npm ci && npm run dev
```

Evaluator token for `/api/sim/*` and the Simulate console: `fraudmesh-evaluator-token` (override with `EVALUATOR_TOKEN`).

## Tests

```bash
pytest ml/tests -q        # 41 tests — incl. test_opacus_layernorm_dp_step, test_validator_rejects_uncited_numbers,
                          #            test_ring_discovery_recall, test_psi_linkage_no_raw_pii
pytest api/tests -q       # 39 tests — incl. test_decision_immutability, test_lens_privacy_redaction,
                          #            test_evaluator_rbac, test_sse_headers + all 14 endpoints
cd web && npm test        # Vitest (store, evidence citations, decision gate, API client, money trail)
cd web && npm run e2e     # Playwright: triage flow, bank-lens fragmentation, keyboard triage,
                          #            simulate flows, trust charts (chromium)
cd web && npm run lighthouse   # Lighthouse budget ≥ 95 on all four categories
```

## Privacy guarantees

- Banks federate **model updates only** — raw transactions never leave the bank boundary.
- Cross-bank linkage uses ECDH-PSI derived `acc_<sha256>` tokens + amount buckets; `hashed_device_id` is salted
  (`dev_<16hex>`). Nothing in the API, contract or console contains raw PII.
- The **Bank Lens** shows each bank exactly what it can observe: external accounts become `ext_<sha256>` stubs,
  external-to-external edges are hidden and the ring visibly fragments.
- Two-Tier DP: head trained with DP-SGD (Opacus, per-sample grads) while the encoder delta is clipped + noised with
  RDP accounting over ε ∈ {1, 2, 4, 8, ∞}.

## Governance

- `contract/CONTRACT_CHANGES.md` freezes the schema vocabulary — no field or enum value may be invented or renamed.
- Decisions are human-in-the-loop: `POST /api/rings/{id}/decision` requires a ≥ 10-char reason and lands in an
  append-only `decisions` table whose SQL triggers reject `UPDATE`/`DELETE`. Corrections are new rows chained with
  `supersedes_decision_id`.
- Every narrative sentence carries evidence citations; the validator rejects any number not derivable from a cited
  record and falls back to templates — the UI shows the provider attribution either way.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for platform-by-platform instructions (Docker Compose, Vercel + Render/Railway, env vars).
