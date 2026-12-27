# Relay

**Investigate IT support tickets, review source-backed guidance, and record what resolved the issue.**

[![CI](https://github.com/devyanshnandeshwar/IT-ticket-analysis1/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/devyanshnandeshwar/IT-ticket-analysis1/actions/workflows/ci.yml)

[Live demo](https://relay.devyansh.tech/) · [Local setup](#setup) · [Documentation](docs/README.md)

![Relay landing page with an interactive guide to ticket intake, triage, evidence review, and outcome recording](screenshots/landing-desktop.png)

## Problem

Two incidents can share the same symptom and require different fixes. For example, a VPN session can connect while internal sites remain unreachable. A support analyst still needs to distinguish a stale gateway profile from other causes and verify that the relevant procedure applies.

## Solution

Relay gives analysts a session-scoped workspace to triage tickets, search past incidents and knowledge articles, and review cited resolution steps. The analyst decides whether to apply a procedure and records the verified result.

### How it works

1. Open the ticket dashboard and create a ticket. Title and symptoms are required. Application, version, environment, and business impact help narrow the investigation.
2. For an assisted ticket, run analysis. The API validates the provider's assessment against the ticket and retrieves evidence only for supported incidents. For a manual ticket, open **Knowledge search**.
3. Check article versions and source excerpts. Answer the diagnostic prompts if Relay needs more evidence. Confirm or correct the classification independently of the resolution.
4. Record a verified resolution with a note. Reopen the ticket if the symptom returns or export the analysis audit for review.

## Live demo

Choose **Open ticket dashboard** on the landing page. Demo sessions last 24 hours. Use synthetic or deidentified inputs. Start with the [VPN walkthrough](docs/demo-walkthrough.md) or use [the hosted demo](https://relay.devyansh.tech/).

## Screenshots

| Ticket queue | Mobile knowledge search |
| --- | --- |
| [![Search for a session ticket by error code and filter by status](screenshots/ticket-queue-desktop.png)](screenshots/ticket-queue-desktop.png) | [<img src="screenshots/search-mobile.png" alt="Knowledge search results on mobile" width="220">](screenshots/search-mobile.png) |

See the full [classification review](screenshots/classification-review-desktop.png) and the [resolution metrics view](screenshots/metrics-desktop.png). Screenshots use synthetic data and the local browser test provider.

## Features

- Search session tickets by title, symptoms, application, or ID. Filter the queue by open or resolved status.
- Review provider-suggested scope, category, and priority. Priority uses impact and urgency, with supporting ticket facts for inferred values.
- Find past incidents and knowledge articles by application, environment, date, and other applicable filters. Inspect the source and version behind each suggested step.
- Keep classifications, corrections, feedback, and verified outcomes in separate audit records.
- Compare mean time to resolve for manual and assisted tickets. View observed and simulated outcomes separately.
- See the shared daily intake and diagnostics token budget update in the workspace.

## Tech stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Astryx | Static landing page and analyst workspace |
| API | FastAPI, Python 3.13, Pydantic | Session-scoped ticket operations, analysis, and audit |
| Storage and search | PostgreSQL, pgvector, SQL migrations | Durable records and versioned evidence |
| AI | Groq through an OpenAI-compatible adapter | Structured intake and diagnostic assessment |
| Hosting | Cloudflare Pages, Render, Supabase | Static frontend, API, and database |
| Verification | pytest, Playwright, GitHub Actions | Backend and browser regression checks |

## Architecture

```mermaid
flowchart LR
    A[Analyst] --> W[Next.js workspace]
    W --> F[FastAPI]
    F --> I[Validate assisted intake]
    I -->|Supported| R[Retrieve eligible evidence]
    I -->|Unclear or unavailable| H[Analyst review]
    F -->|Manual search| R
    R <--> D[(Active evidence corpus)]
    R --> G[Check applicability and diagnostic facts]
    G --> H
    F -. Budgeted intake and diagnostic calls .-> P[Provider]
    H --> O[Record feedback or verified outcome]
    O --> F
```

See the [architecture and API reference](docs/ARCHITECTURE.md) and the [intake and classification guide](docs/HYBRID_CLASSIFICATION.md).

## Setup

Use Python 3.13 and Node.js 22. Run the API from the repository root.

```bash
git clone https://github.com/devyanshnandeshwar/IT-ticket-analysis1.git
cd IT-ticket-analysis1
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.lock
APP_MODE=demo DATABASE_URL= OPENAI_API_KEY= python -m uvicorn backend.ticket_api.main:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal, start in the same repository root.

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

Open [the local workspace](http://localhost:3000). The no-key setup supports ticket creation, manual search, and outcome tracking. Assisted analysis can leave the ticket pending review because it needs provider validation before retrieval. Restarting the API clears in-memory tickets.

| Variable | When to set it |
| --- | --- |
| `APP_MODE` | Use `demo` for in-memory storage and `hosted` on Render. |
| `DATABASE_URL` | Set for persistent PostgreSQL. Apply migrations and seed the evidence corpus first. |
| `NEXT_PUBLIC_API_BASE_URL` | Set at frontend build time. The example uses `http://localhost:8000`. |
| `CORS_ORIGINS` | Match the exact frontend origins when they differ from `http://localhost:3000`. |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | Set on the backend to connect a provider. Use the compatible endpoint for Groq. |
| `ENABLE_OPENAI_CLASSIFICATION`, `OPENAI_CLASSIFICATION_MODEL`, `CLASSIFICATION_DAILY_TOKEN_BUDGET` | Enable provider intake and diagnostics with an explicit model and positive budget. |

See the [deployment guide](docs/DEPLOYMENT.md) for persistent setup, provider flags, and verification commands.

## Project structure

| Path | Contents |
| --- | --- |
| `frontend/src/app/` | Landing page and analyst workspace |
| `frontend/e2e/` | Browser workflows and screenshot sources |
| `backend/ticket_api/` | API routes, intake, evidence retrieval, and storage |
| `backend/scripts/` | Data import, migrations, seeding, training, and offline evaluation |
| `backend/data/`, `data/supplied/` | Normalized evidence, taxonomy, frozen benchmark artifacts, and synthetic inputs |
| `db/migrations/` | Session, evidence, budget, and corpus schema |
| `eval/`, `docs/` | Benchmark artifacts, architecture, and operating guides |

## What we built

The hackathon prototype covers ticket intake, evidence search, diagnostic questions, analyst review, feedback, and verified resolution. The fork adds an interactive landing page, a searchable queue, versioned evidence, and live budget reporting. See the [project handoff](docs/project-plan.md) and [verification record](docs/IMPLEMENTATION_STATUS.md).

## Challenges and lessons

- Similar wording can hide different causes. Relay checks the application version and diagnostic clues before offering cited steps.
- Classification and evidence applicability are separate decisions. A plausible category can still come with a request for more information.
- The offline benchmark uses authored incidents and a historical classifier. It can catch regressions in that setup. Hosted provider accuracy and analyst time savings need separate studies. See the [evaluation report](docs/evaluation-report.md).

## What's next

- Build an independent challenge set of deidentified incidents with analyst-reviewed outcomes.
- Measure hosted provider accuracy, cost, and latency on the same labeled cases.
- Compare manual and assisted resolution time in a controlled analyst study.

## Team and contributing

Devyansh Nandeshwar maintains this fork. Akhil T contributed to the upstream implementation. See the [contributor history](https://github.com/devyanshnandeshwar/IT-ticket-analysis1/graphs/contributors) and [project handoff](docs/project-plan.md).

Open changes against the fork's `main` through a feature branch and pull request. See the [Git workflow](docs/git-workflow.md).

## License

The repository includes a [BoardUI component license](frontend/BOARDUI-LICENSE). A repository-wide license has yet to be published.
