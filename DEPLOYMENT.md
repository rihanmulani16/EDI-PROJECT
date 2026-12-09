# FraudMesh deployment instructions

Three targets are provided: Docker Compose (self-hosted), Vercel (console) + Render (API), and Railway (API).
The API image runs the full ML stack and serves `data/processed` (generated at image build time).

## Easiest path to the public internet (3 steps)

**Step 1 — console (≈2 minutes, free).**
Deploy the `web/` folder to Vercel: import the GitHub repo in the Vercel dashboard with
*Root Directory = `web`*, framework **Vite**, build `npm run build`, output `dist`, install
`npm ci --no-audit` (a ready `web/vercel.json` handles SPA fallback + `/api` proxying), or run
`npx vercel --prod` from `web/`. Done — the console is live on `https://<project>.vercel.app`.

**Step 2 — API (≈3 minutes).**
On [Render](https://render.com): *New → Blueprint* → select this repo (`render.yaml` provisions
`fraudmesh-api` with healthcheck `/api/health`). Alternatives: `railway up` (uses `railway.toml`),
or `docker compose -f infra/docker-compose.yml up --build` on any VPS.

**Step 3 — connect (1 env var).**
Set `API_PROXY_URL=https://<your-api-host>` in Vercel → Settings → Environment Variables → Redeploy.
The console instantly serves live data. Verify with
`API=https://<your-api-host> EVALUATOR_TOKEN=fraudmesh-evaluator-token ./scripts/api_smoke.sh`
(16/16 checks across all 14 endpoints).

## Environment variables

| Variable | Default | Used by | Meaning |
| --- | --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./fraudmesh.db` | api | `postgresql+psycopg2://user:pass@host:5432/db` in production |
| `EVALUATOR_TOKEN` | `fraudmesh-evaluator-token` | api | Bearer token required for `/api/sim/*` and ground truth |
| `DATA_DIR` | `data/processed` | api | Directory with parquet + metrics from `python -m ml.export_parquet` |
| `DEMO_READ_ONLY` | `0` | api | `1` blocks decision writes with `403 read_only_mode` |
| `API_PROXY_URL` | — | vercel | Origin of the deployed API for `/api/*` rewrites |
| `VITE_API_URL` | `` (same origin) | web build | Absolute API base if not reverse-proxied |
| `PORT` | `8000` | api | Platform-assigned port (Render/Railway inject this) |

## 1 — Docker Compose (self-hosted, full stack)

```bash
docker compose -f infra/docker-compose.yml up --build
# console → http://localhost:3000   API docs → http://localhost:8000/docs
```

- `api` builds `infra/Dockerfile.api` (Python 3.11, CPU torch, corpus pre-generated at build).
- `web` builds `infra/Dockerfile.web` (Node 22 → nginx; `/api` reverse-proxied with SSE buffering disabled).
- `db` is Postgres 16; set `DATABASE_URL` to point at it (compose wires this automatically).

## 2 — Vercel (console) + Render (API)

**API on Render** — Blueprint (`render.yaml`):

```bash
# render.yaml defines fraudmesh-api (Docker, healthCheckPath /api/health)
# In the Render dashboard: New → Blueprint → select this repo → apply
# Set DATABASE_URL to a Render Postgres instance; EVALUATOR_TOKEN is auto-generated
```

**Console on Vercel** (`vercel.json`):

```bash
npm i -g vercel
vercel link
vercel env add API_PROXY_URL production   # e.g. https://fraudmesh-api.onrender.com
vercel --prod
```

`vercel.json` builds `web/` as a Vite app and rewrites `/api/:path*` to `${API_PROXY_URL}`, preserving SSE
(`Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`).

## 3 — Railway (API)

```bash
railway init
railway up            # builds infra/Dockerfile.api (railway.toml)
railway variables set DATABASE_URL=postgresql://... EVALUATOR_TOKEN=...
```

`railway.toml` sets the `/api/health` healthcheck and restart policy.

## Post-deploy smoke checks

```bash
curl -s $API/api/health | jq .status            # "ok"
curl -s $API/api/rings | jq .total              # seeded rings from data/processed
curl -sN $API/api/stream/rings | head -3        # SSE keepalive frame
curl -s -X POST $API/api/rings/<ring_id>/decision \
  -H 'X-FraudMesh-Role: analyst' -H 'X-FraudMesh-Actor: smoke' \
  -H 'Content-Type: application/json' \
  -d '{"action":"escalate_to_team","reason":"smoke test decision with sufficient reason text"}'  # 201
curl -s -X POST $API/api/sim/poison -H 'X-FraudMesh-Role: evaluator' \
  -H 'X-Evaluator-Token: <token>' -H 'Content-Type: application/json' \
  -d '{"attack":"signflip","compromised_bank":"B","intensity":0.8}' | jq .fedavg_auroc_estimate
```

## CI

`.github/workflows/ci.yml` runs: contract-sync (regenerated `openapi.yaml`/clients must be committed),
ml tests (41), api tests (39), web typecheck + Vitest (27), Playwright E2E + Lighthouse ≥ 95,
docker-compose validation + image builds. Any drift or regression fails the pipeline.
