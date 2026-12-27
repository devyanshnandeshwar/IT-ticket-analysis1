<div align="center">

# Relay — Intelligent IT Ticket Analysis & Resolution Assistant

### Classify incidents, find relevant history, and review source-backed resolution steps in one analyst workspace.

[![CI](https://github.com/devyanshnandeshwar/IT-ticket-analysis1/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/devyanshnandeshwar/IT-ticket-analysis1/actions/workflows/ci.yml)
![Next.js](https://img.shields.io/badge/Next.js-16-black?logo=nextdotjs)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.13-009688?logo=fastapi)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql)

</div>

## Problem

An IT analyst receiving a new incident must identify its category, find relevant past tickets and knowledge articles, check whether a suggested fix applies, and record the outcome. Similar-looking tickets can still have different causes or unsuccessful prior fixes.

## Solution

Relay brings ticket intake, historical search, classification, diagnostic questions, cited resolution steps, analyst feedback, and outcome tracking into one workspace. It presents uncertain results for review and never executes a remediation or closes a ticket automatically.

### How it works

1. **Create a ticket:** enter a title and description. Expand optional details to add the application, environment, business context, or choose a manual workflow. AI analysis suggests priority from the incident facts; users do not choose severity during creation.
2. **Find evidence:** search knowledge articles and historical incidents available when the ticket was created. Manual tickets can search without model analysis.
3. **Review intake and evidence.** Category is an optional hint. Relay checks scope and symptoms before retrieval. Missing AI access leaves the ticket pending analyst review. The workspace streams the shared daily budget and selected model.
4. **Record the decision:** confirm or correct the classification, rate matches and paths, then separately verify resolution or reopen the ticket. Export the session audit when needed.

## Demo and screenshots

The [hosting guide](docs/RELAY_HOSTING.md) records the fork’s configured demo endpoints. For a disposable session, follow [Run locally](#run-locally). In-memory tickets disappear when the backend restarts.

| Ticket analysis and classification review | Knowledge search on mobile |
| --- | --- |
| <img src="screenshots/classification-review-desktop.png" alt="Ticket analysis with classification review, diagnostic questions and retrieved evidence" width="600"> | <img src="screenshots/search-mobile.png" alt="Mobile knowledge search with ranked historical tickets and articles" width="260"> |

The screenshots contain synthetic incidents. Some suggested steps remain hidden until an analyst confirms diagnostic clues.

## Features

- **Ticket classification:** structured provider intake with taxonomy and ticket evidence checks. Only supported incidents proceed to retrieval.
- **Ticket queue:** find session tickets by title, description, application, or ID and filter by open or resolved status.
- **Evidence search:** historical tickets and knowledge articles with application, environment, date, status, and support-group filters. Similarity means a candidate, not a confirmed duplicate.
- **Guarded resolution paths:** reviewed sources, compatible versions, diagnostic confirmation, permission checks, and complete source-cited steps. Missing evidence leads to clarification or escalation.
- **Analyst review and audit:** confirm or correct a classification, leave feedback, inspect prior analyses, and export the session audit JSON.
- **Outcome tracking:** separate resolve/reopen events and a descriptive manual-versus-assisted mean time to resolve (MTTR) view.
- **Repeatable verification:** backend and PostgreSQL tests, browser workflows, and validation/test reports on the supplied synthetic dataset.

## Tech stack and hosting

| Layer | Implemented technology | Hosting plan |
| --- | --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, local shadcn-style components | Cloudflare Pages static export |
| API | Python 3.13, FastAPI, Pydantic, Uvicorn | Render web service |
| Data and search | PostgreSQL, full-text search, optional pgvector, versioned SQL migrations | Supabase PostgreSQL |
| Classification | Groq through the OpenAI-compatible provider | API-side processing on Render |
| Sessions | Short-lived bearer tokens scoped to a synthetic demo workspace | Stored by the API in PostgreSQL |
| CI | GitHub Actions, pytest, Next.js build, Playwright | GitHub Actions |

The fork’s hosting configuration uses Cloudflare Pages, Render and Supabase. The interactive landing page uses Astryx, and the workspace uses local UI components. [Hosting configuration](docs/RELAY_HOSTING.md)

## Architecture

```mermaid
flowchart LR
    Analyst[IT analyst] --> Web[Next.js static frontend<br/>Cloudflare Pages]
    Web -->|Bearer session and idempotency key| API[FastAPI<br/>Render]
    API --> DB[(PostgreSQL and pgvector<br/>Supabase)]
    API --> Intake[Provider intake and priority]
    Intake -->|supported| Search[Filter and rank historical tickets<br/>and knowledge articles]
    Search --> DB
    Search --> Analysis[Diagnostics,<br/>source-checked resolution paths]
    Analysis --> API
    Intake -->|unclear or offline| Review
    API --> Review[Feedback, audit,<br/>resolve and reopen events]
    Review --> DB
```

The browser never receives the database password or OpenAI key. The API validates inputs, scopes records to a demo session, and stores the original analysis alongside later review events. See [the full architecture](docs/ARCHITECTURE.md) and [classification design](docs/HYBRID_CLASSIFICATION.md).

## Data and evaluation

The balanced v2 synthetic dataset contains **1,000 historical tickets, 100 validation inputs, and 200 test inputs**. Every split has equal subcategory counts and equal P1–P4 counts. Its **178 KB applicability records derive from 48 original articles**, scoped to four fictional workspaces. The offline benchmark classifier trains only on eligible resolved historical tickets available at intake time. Validation labels inform its confidence policy; test labels are used for scoring, not prediction.

In the historical offline benchmark, on the 176 Normal-access v2 test inputs scored with local memory retrieval, subcategory macro-F1 was **0.942**. **All classifications require review** because no validation threshold met the existing reliability criterion. Application-only test classification dropped from 100% on v1 to 8.5% on v2. The 20 unseen-cause queries all withheld resolution recommendations. This agent-authored synthetic development benchmark does not establish production accuracy or real-world time savings. No live OpenAI or v2 PostgreSQL quality comparison has been run. See the [evaluation report](docs/evaluation-report.md) and [dataset improvement report](docs/dataset-v2-report.md).

## Run locally

You need **Python 3.13** and **Node.js 22 or newer**. From the repository root, start the disposable demo backend:

```bash
git clone https://github.com/devyanshnandeshwar/IT-ticket-analysis1.git
cd IT-ticket-analysis1
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.lock
APP_MODE=demo uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

In another terminal, start the frontend:

```bash
cd IT-ticket-analysis1/frontend
npm ci
cp .env.example .env.local
npm run dev
```

Without a configured AI provider, ticket creation, analyst review, and manual search remain available. Open [http://localhost:3000](http://localhost:3000), start a demo session, and create a ticket. API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs). For persistent local PostgreSQL, migrations, seeding, and cloud setup, follow [DEPLOYMENT.md](docs/DEPLOYMENT.md).

### Environment variables

| Variable | Where | Purpose |
| --- | --- | --- |
| `APP_MODE=demo` | Backend | Explicitly selects disposable in-memory storage for the quick start. |
| `DATABASE_URL` | Backend | Required for persistent PostgreSQL and hosted mode; keep it server-side. |
| `CORS_ORIGINS` | Backend | Exact allowed frontend origins; defaults to `http://localhost:3000`. |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend | Public API origin; the example uses `http://localhost:8000`. |
| `OPENAI_API_KEY` | Backend, optional | Enables the server-side provider; never put it in the frontend. |
| `ENABLE_OPENAI_CLASSIFICATION`, `OPENAI_CLASSIFICATION_MODEL`, `CLASSIFICATION_DAILY_TOKEN_BUDGET` | Backend, optional | Enable budgeted intake and diagnostics after migration 003. Use OPENAI_BASE_URL for a compatible endpoint. |
| `ENABLE_EMBEDDINGS`, `ENABLE_OPENAI_RESOLUTIONS` | Backend, optional | Separate paid features; both default to `false`. |

Use [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example) as configuration references. Do not commit real credentials.

## Project structure

```text
backend/
  ticket_api/       FastAPI routes, analysis, classification, provider, storage
  scripts/          Import, migration, seed, calibration, evaluation, reports
  data/             Taxonomy, confidence policy, normalized synthetic evidence
  tests/            Unit and PostgreSQL integration tests
frontend/
  src/app/          Next.js workspace
  src/components/   UI and classification review
  e2e/              Playwright workflows
db/migrations/      Versioned PostgreSQL and pgvector schema
data/supplied/      Original supplied synthetic CSVs
eval/hosted/        Reproducible validation and test reports
docs/               Architecture, deployment, requirements and handoff
render.yaml         Render service blueprint
```

## Challenges and lessons

- **Avoiding future-data leakage:** historical evidence and training records are cut off at the ticket's intake time; validation and test labels are kept out of prediction.
- **Handling confident mistakes:** local confidence is checked against validation observations and retrieved evidence. Uncertain cases remain visible for analyst review, and model self-reported confidence never approves itself.
- **Keeping recommendations traceable:** the API copies complete steps from applicable reviewed sources, with exact citations. A model cannot add an operational command or skip a prerequisite.

## Team and next steps

The five-person ownership plan assigns roles rather than inventing teammates' names:

| Role | Responsibility |
| --- | --- |
| M1 | Frontend design, responsive UI, Cloudflare Pages, BoardUI identification |
| M2 | Frontend/API integration, error states, browser QA |
| M3 | FastAPI contracts, sessions, lifecycle, Render runtime |
| M4 | Classification, retrieval, evidence gates, optional model integration |
| M5 | Dataset, Supabase schema, seeding, evaluation |

See [the handoff plan](docs/project-plan.md) for acceptance work. Before a hosted demonstration, the team needs to assign names, provision and connect the three cloud services, run the hosted acceptance flow, and select an OpenAI model and budget if paid features are desired. Enterprise identity, retention policy, an independently labelled challenge set, and a human MTTR study remain future work.

## Contributing

Use a personal branch, run the relevant backend and frontend checks, and open a pull request for review. Keep commit messages clear and sign commits with `git commit -S`. See [the Git workflow](docs/git-workflow.md) and [verification commands](docs/DEPLOYMENT.md#verification-commands). No license file has been added; reuse terms should be agreed by the team before public distribution.

Classifier retraining and retrieval experiments: [implementation report](docs/classifier-rag-implementation.md).
