# Run and deploy Relay

## Start the local demo

Use Python 3.13 and Node.js 22. At the repository root, install the backend dependencies and start the API.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.lock
APP_MODE=demo DATABASE_URL= OPENAI_API_KEY= python -m uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

In another terminal at the repository root, start Next.js.

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

Open [the local frontend](http://localhost:3000) and choose **Open ticket dashboard**. The [API docs](http://localhost:8000/docs) are available while FastAPI runs. The in-memory demo clears its sessions and tickets on restart. Without a provider, use manual knowledge search and record outcomes. Assisted tickets can remain pending review.

## Run with PostgreSQL

From the repository root with the virtual environment active, start a disposable local database, apply the four SQL migrations, and seed the bundled corpus.

```bash
docker compose -p ticket-assistant -f db/compose.yaml up -d --wait
export DATABASE_URL='postgresql://ticket_demo:local-demo-only@localhost:55432/ticket_demo'
python -m backend.scripts.migrate
python -m backend.scripts.seed
APP_MODE=hosted OPENAI_API_KEY= python -m uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

The seed command stages the versioned corpus and activates it after count validation. Keep the original numbered migrations intact after deployment. Apply a new numbered migration for schema changes. A deployed runtime login uses the `ticket_api` role. Migration and seed operations require a separate database connection with write privileges for schema or evidence.

## Configure provider intake

Use [the backend environment example](../backend/.env.example) as a reference. Export variables for the local API process or set them in Render. For Groq, set `OPENAI_BASE_URL=https://api.groq.com/openai/v1`.

| Variable | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Backend secret for the configured provider |
| `ENABLE_OPENAI_CLASSIFICATION` | Set to `true` for assisted intake and diagnostic checks |
| `OPENAI_CLASSIFICATION_MODEL` | Account-supported model that accepts the structured request |
| `CLASSIFICATION_DAILY_TOKEN_BUDGET` | Positive daily token limit for intake and diagnostics |
| `OPENAI_CLASSIFICATION_REASONING_EFFORT` | Optional, for a model that supports the parameter |
| `ENABLE_OPENAI_RESOLUTIONS`, `OPENAI_MODEL` | Optional model selection of existing source steps |
| `ENABLE_EMBEDDINGS`, `RAG_RETRIEVAL_MODE` | Optional embedding access and retrieval-policy override |

Keep backend keys out of frontend builds. Intake and diagnostics share the daily token budget. Embedding and resolution calls have separate usage. Seed with `--embed` only when you have an embedding-capable configuration compatible with `text-embedding-3-small` and its 1,536 dimensions. Default seeding makes no provider call.

## Deploy the fork's main branch

Use the existing services listed in [Relay hosting](RELAY_HOSTING.md). A push to the fork's `main` can deploy both services.

1. On Supabase, apply migrations through 004 and stage the corpus with a database owner connection. Grant the restricted runtime login the `ticket_api` role.
2. On Render, configure `APP_MODE=hosted`, the runtime `DATABASE_URL`, exact frontend origins in `CORS_ORIGINS`, and any provider secrets. Use the build and startup commands in [render.yaml](../render.yaml). The existing service is managed directly.
3. On Cloudflare Pages, set the frontend root to `frontend`, the build command to `npm ci && npm run build`, and the output directory to `out`. Set Node to 22 and `NEXT_PUBLIC_API_BASE_URL` to the Render origin before building.
4. Open the frontend and check the API's `/health`. Test a manual ticket, an assisted ticket, and session isolation with synthetic data.

## Verification commands

With the virtual environment active and the disposable database running, check the backend and run the offline replay.

```bash
python -m pip install -r backend/requirements.lock -r backend/requirements-ml.txt
TEST_DATABASE_URL='postgresql://ticket_demo:local-demo-only@localhost:55432/ticket_demo' python -m pytest backend/tests -q
python -m backend.scripts.evaluate --split validation
python -m backend.scripts.evaluate --split test
```

To replay PostgreSQL retrieval, seed the disposable database, set `DATABASE_URL` to that database, and add `--postgres` to both evaluation commands.

For the browser suite, keep the root `.venv` available and release ports 3000 and 8000 before running the suite.

```bash
cd frontend
npm ci
npm run build
npx playwright install chromium
npm run test:e2e
```

The browser suite serves the static export and starts a disposable API with a deterministic provider. It does not use hosted credentials. See the [verification record](IMPLEMENTATION_STATUS.md).
