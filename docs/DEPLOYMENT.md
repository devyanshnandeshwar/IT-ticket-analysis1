# Setup and hosting

For the deployed repository copy, provider settings, and environment-file locations, see [Relay hosting](RELAY_HOSTING.md).

The selected deployment is Cloudflare Pages → Render FastAPI → Supabase PostgreSQL. No cloud resources or paid provider calls are created by these instructions automatically.

## Relay deployment

The public demo is intended for `https://relay.devyansh.tech`, with no sign-in requirement and only the supplied synthetic data. These are deployment settings, not confirmation that the site is live.

- Cloudflare Pages: connect `akhilt2/IT-Ticket-Analysis`, production branch `main`, root `frontend`, build `npm ci && npm run build`, output `out`, Node 22. Enable production deployments on pushes to `main`. Set `NEXT_PUBLIC_API_BASE_URL` to the actual Render service URL before building, then associate the custom domain through Pages before configuring its DNS record.
- Render: the root blueprint defines `relay-api`, the Free plan, Singapore, and automatic deployments on commits to `main`. The service is allowed to sleep when idle; do not add keep-alive pings. Its CORS origin is `https://relay.devyansh.tech`.
- Supabase: use the existing HCLTech project in Tokyo (`ap-northeast-1`), as selected by the owner. Use the TLS session pooler if direct IPv6 connectivity is unavailable; no paid IPv4 add-on is required for that path.
- AI: classification, embeddings, and resolution selection are enabled in the blueprint. Both text features use `gpt-4.1-mini`; embeddings use `text-embedding-3-small`. The owner's demo spending target is USD 5/day. `CLASSIFICATION_DAILY_TOKEN_BUDGET=1000000` limits conservative classification token reservations; it is not a total dollar cap and does not limit embedding or resolution costs. Review total OpenAI usage separately.
- Database preparation: apply all migrations, create a separate runtime login granted the `ticket_api` role, and seed with `--embed` using the backend OpenAI key before starting the service. Keep administrative credentials out of Render's runtime environment.

The OpenAI key and both database connections must be supplied securely. Do not commit them. Cloud account access, GitHub repository authorization, DNS association, model access, migrations, embedding seeding, and the hosted acceptance checks below are still required.

## Local setup

Use Python 3.13 and Node 22 or newer. Run from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.lock
cd frontend
npm ci
cd ..
```

For an explicit disposable demo, run:

```bash
APP_MODE=demo uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`, start a session, and create a ticket. Example: application `Corporate Workspace`, version `5.2`, environment `prod`, description `Private sites are unreachable. The profile still lists the previous gateway. VPN-201.` Use only synthetic/deidentified information. API docs are at `http://localhost:8000/docs`.

For durable local PostgreSQL:

```bash
docker compose -p ticket-assistant -f db/compose.yaml up -d --wait
export DATABASE_URL='postgresql://ticket_demo:local-demo-only@localhost:55432/ticket_demo'
python -m backend.scripts.migrate
python -m backend.scripts.seed
uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

The Compose password is deliberately local-demo-only; never use it for hosted accounts. Migrations are checksum-tracked and transactional. Do not edit applied migrations; add a new numbered file.

## Supabase

1. Create/select a project and copy its PostgreSQL connection string. Use the direct connection if supported, otherwise the session pooler for IPv4. Require TLS (`sslmode=require`). The API uses a bounded pool of five connections. Do not substitute transaction pooling without checking driver compatibility. [Connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres).
2. Set `DATABASE_URL` locally to an administrative migration connection, then run `python -m backend.scripts.migrate` and `python -m backend.scripts.seed`. This imports the supplied corpus and enables pgvector. Seed without `--embed` makes no model call.
3. Create a separate login with a unique password through your database administrator and grant it the `ticket_api` role. That role is created by migration 002, has application DML/read privileges, and no DDL or evidence-writing privilege. Use this login's TLS connection in Render. Keep migration credentials separate.
4. Do not expose the SQL password, service-role key or admin connection to Cloudflare or the browser. This architecture uses SQL directly, so the frontend does not need a Supabase key.
5. RLS is enabled; public browser roles receive no permissive policy. The trusted API role has table permissions, while the API enforces per-session ownership. Supabase Auth integration is not part of the synthetic demo.

## Render API

Use the repository-root `render.yaml` blueprint, or configure a Python web service manually:

| Setting | Value |
| --- | --- |
| Root directory | Repository root |
| Build | `pip install -r backend/requirements.lock` |
| Start | `uvicorn backend.ticket_api.main:create_app --factory --host 0.0.0.0 --port $PORT --no-access-log` |
| Health path | `/health` |
| Python | 3.13.9 |
| Persistent storage | Supabase; no local disk required |

Required configuration: runtime `DATABASE_URL` and exact `CORS_ORIGINS` (comma-separated for additional domains). Set `APP_MODE=hosted`. Do not use a wildcard origin. Relay's blueprint uses the custom domain above and requires the OpenAI key, models, and classification budget because all three AI features are enabled. Auto-deploy follows commits to `main`; production promotion remains `working` → `main`. [Render FastAPI guide](https://render.com/docs/deploy-fastapi).

Choose a Render plan for the demo's availability needs. Cold starts and plan limits affect latency; no free-tier uptime promise is made. Apply migrations and seed using administrative credentials before starting the API.

## Cloudflare frontend

Create a Pages project connected to this GitHub repository:

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Build | `npm ci && npm run build` |
| Output directory | `out` |
| Node | 22 |
| Build variable | `NEXT_PUBLIC_API_BASE_URL=https://YOUR-API.onrender.com` |

The API URL is public and embedded at build time. Rebuild after changing it. Add the exact Pages/custom domain origin to Render's CORS list. `frontend/public/_headers` adds basic static-response security headers. The app needs no Pages Functions or server secrets. [Cloudflare static Next.js guide](https://developers.cloudflare.com/pages/framework-guides/nextjs/deploy-a-static-nextjs-site/).

Workers is an alternative only if later requirements need server-side Next.js behavior. Keep the current static export for the implemented flows.

## Optional OpenAI integration

No API key is included in the problem statement, dataset, or committed code. Create/provide a key through your own OpenAI account and store it in Render secrets or an ignored local environment file. Model availability and billing depend on that account.

- `OPENAI_API_KEY`: optional. Missing key uses local classification and visible extractive resolution steps.
- `OPENAI_MODEL`: defaults to `gpt-4.1-mini`; override with an account-supported model compatible with the adapter.
- `ENABLE_EMBEDDINGS`: defaults to `false`.
- `ENABLE_OPENAI_CLASSIFICATION`: defaults to `false`; enabling it also requires an explicit `OPENAI_CLASSIFICATION_MODEL` and positive `CLASSIFICATION_DAILY_TOKEN_BUDGET`. Apply migration 003 first. See [hybrid classification](HYBRID_CLASSIFICATION.md) for setup, confidence limitations and bounded paid evaluation.
- `ENABLE_OPENAI_RESOLUTIONS`: defaults to `false`; opt in separately to the legacy source-step selection call. Its cost is outside the classification budget.
- Embeddings use `text-embedding-3-small` at 1,536 dimensions. Run `python -m backend.scripts.seed --embed` explicitly to create them, then enable query embeddings. This command makes API calls and may incur costs. Do not claim hybrid semantic quality before evaluating it.

The provider adapter uses a 20-second timeout per request and no SDK retries. A model failure is surfaced as degraded extractive output. The browser allows 60 seconds for analysis. The source-step validator still applies to every model response.

## Verification commands

```bash
# PostgreSQL must be a disposable test database, not the hosted application database.
TEST_DATABASE_URL='postgresql://ticket_demo:local-demo-only@localhost:55432/ticket_demo' python -m pytest backend/tests -q
python -m backend.scripts.evaluate --split validation
python -m backend.scripts.evaluate --split test
# Optional: repeat against PostgreSQL using an already migrated/seeded database.
python -m backend.scripts.evaluate --split validation --postgres
python -m backend.scripts.evaluate --split test --postgres
cd frontend
npm run build
npx playwright install chromium
npm run test:e2e
```

Playwright starts a local API and serves the actual static export; ports 8000 and 3000 must be free. It uses synthetic memory data and explicitly disables provider credentials. CI runs PostgreSQL tests, evaluation, a production build, and browser workflows.

Before sharing a hosted demo, verify: create → analyze → confirm source → feedback → resolve → reopen → export, a manual ticket, cross-session 404s, and persistence after a Render restart. These hosted checks require configured cloud accounts and are separate from the local tests.


## Versioned classifier and corpus prerequisite

The local retraining implementation requires migration 004 and a fully staged/activated corpus for PostgreSQL serving. Database preparation is a separate authorized operation; it was not performed by the implementation task. Seeding retains versioned snapshots and atomically changes the active pointer, excluding stale v1 IDs. An unmatched classifier/corpus snapshot abstains rather than accepting categories. Pair any corpus rollback with its matching classifier artifact.

The checked-in JSON classifier needs no ML training dependencies at runtime. Training or serving an explicitly configured trusted joblib candidate additionally uses `backend/requirements-ml.txt`. The validation-selected retrieval policy defaults to lexical mode; `RAG_RETRIEVAL_MODE=dense` or `fused` is an experimental operator override, with separate untuned candidate defaults. Dense/fused quality has not been measured locally. See [the implementation report](classifier-rag-implementation.md) before selecting a model or changing a database.
