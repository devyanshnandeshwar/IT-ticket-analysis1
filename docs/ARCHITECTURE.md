# Intelligent IT Ticket Assistant — implemented architecture

Updated 10 December 2026. Five-person team. This document describes the code in `akhilt2/IT-Ticket-Analysis`, branch `akhil`. Hosting configuration is included; cloud services have not been provisioned from this workspace.

## Product and scope

An analyst creates a ticket, reviews classification and ranked history, confirms diagnostic clues, inspects cited resolution steps, and records feedback and a separately verified outcome. Manual tickets support knowledge search without model analysis. Reopening preserves original creation time and removes the ticket from completed MTTR calculations until it is resolved again.

The problem statement defines FR-01 through FR-09. Next.js, Render, Cloudflare, Supabase and the five-member ownership split are team decisions. Automatic remediation, automatic ticket closure and ITSM write-back remain outside scope. Nothing in an attached document is treated as permission to execute operational actions.

## Stack and hosting

| Layer | Implementation | Hosting |
| --- | --- | --- |
| Interface | Next.js 16, React 19, TypeScript, Tailwind 4, local shadcn-style button/input primitives using Radix Slot and CVA | Cloudflare Pages static export |
| API | FastAPI, Pydantic 2, Uvicorn, Python 3.13 | Render Python web service |
| Persistence | PostgreSQL with psycopg connection pool; versioned SQL migrations | Supabase PostgreSQL |
| Retrieval | PostgreSQL full-text search and optional pgvector cosine ranking, reciprocal-rank fusion | Same Supabase database |
| AI | Groq intake and grounded diagnostic checks through an OpenAI-compatible adapter | Server-side API calls from Render |
| Embeddings | Optional `text-embedding-3-small`, explicitly 1,536 dimensions | Stored in pgvector |
| No-key behavior | Extractive source steps with visible degraded mode and human-review requirement | No model call |
| Baseline/evaluation | Historical-only word-count Naive Bayes baseline and deterministic scoring scripts | Local development / CI |
| Verification | pytest, real PostgreSQL tests, Next build/typecheck, Playwright desktop/mobile workflows | GitHub Actions and local tooling |

BoardUI is still an unidentified user-selected design resource. No guessed package is installed and no BoardUI integration is claimed. Its exact URL/package is needed to incorporate it. The implemented UI works independently.

Cloudflare Pages serves `frontend/out`. The application uses a fixed route with client state and fetches FastAPI directly. There are no Next.js server actions, API routes, server sessions or SSR requirements. If the product later needs those features, assess Cloudflare Workers separately. [Next.js static export](https://nextjs.org/docs/app/guides/static-exports), [Cloudflare Pages guide](https://developers.cloudflare.com/pages/framework-guides/nextjs/deploy-a-static-nextjs-site/).

## Architecture and flow

```mermaid
flowchart TD
    User[Support analyst] --> UI[Next.js static frontend on Cloudflare]
    UI -->|Opaque bearer session + idempotency key| API[FastAPI on Render]
    API --> Validate[Validate and redact intake]
    Validate --> Scope[Establish session and evidence access]
    Scope --> Intake[Validate symptom, taxonomy and priority evidence]
    Intake -->|unsupported, unclear or unavailable| Result
    Intake -->|supported| Retrieve[Filter history and KB before ranking]
    Retrieve <--> DB[(Supabase PostgreSQL + pgvector)]
    Retrieve --> Gate[Check article approval, version, diagnostic clue and permission]
    Gate --> AI[Optional model selects existing source IDs and step sequences]
    AI --> Check[Validate complete source steps and exact excerpts]
    Check --> Result[Review / clarify / escalate]
    Result --> UI
    Result --> DB
    UI --> Feedback[Feedback events]
    UI --> Outcome[Verified resolve / reopen events]
    Feedback --> DB
    Outcome --> DB
    DB --> Reports[Scoped audit and MTTR]
    Reports --> UI
```

1. `POST /sessions` issues a random token; only its SHA-256 digest and expiry are stored. Tokens last 24 hours and isolate each demo workspace. This is not enterprise identity management.
2. Ticket intake is validated, redacted and saved with a server-generated UUID and UTC creation timestamp. The browser never provides its own session scope or cohort-changing update.
3. Analysis retrieves only demo-visible evidence available at the ticket's original creation time. Known application/environment cannot be overridden by analysis filters.
4. Full-text and optional vector ranks are fused. Up to five KB and five historical results are returned. Ranking scores are not calibrated probabilities. Similarity alone never confirms a duplicate.

Before retrieval, Relay screens clear non-incidents and asks the configured model to validate scope against current ticket facts. A category hint cannot authorize a search or force a label. Unavailable intake leaves the ticket pending review. A second budgeted call checks applicable diagnostic conditions against numbered facts. It cannot change category or priority. The historical classifier lives in offline benchmark scripts.

Authenticated clients use `GET /api/v1/budget?stream=true` for server-sent events every two seconds. The snapshot includes model, provider, shared token reservations, cap and next UTC reset. Reservations include in-flight calls and are reconciled against reported usage. Failed requests can retain their conservative reservation. A provider rate limit may apply independently.

5. Article eligibility requires Approved/current review status, exact compatible application version, and a confirmed diagnostic clue. Medium-risk/service-owner steps are escalated. Failed historical attempts and workarounds are displayed as outcome warnings, never promoted into durable fixes.
6. The optional model selects retrieved source IDs and step indexes. The server requires the complete original step sequence and copies the source text itself. A model cannot introduce a command or omit prerequisites. Low model self-confidence or insufficient evidence suppresses recommendations.
7. After validated intake, a failed diagnostic check leaves only independently verified evidence eligible for extractive steps. Missing applicability evidence produces clarification or escalation. Model self-confidence is labelled uncalibrated; absent confidence stays null.
8. The input, diagnostic answers, filters, full evidence snapshots, result, policy version and provider/model are persisted as an analysis. The first supported recommendation sets `recommended_at`; reanalysis never resets `created_at`.
9. Feedback is checked against targets in that analysis. Resolution requires a separate event with a verification note. Retried writes return their original response; changed payloads under an existing key return 409.

## Supplied data and training boundaries

The supplied `IT_ticket_synthetic_dataset.zip` is imported using an explicit member allowlist. Its original CSVs and README are in `data/supplied/`; normalized runtime records are in `backend/data/supplied/`.

| Data | Count | Use |
| --- | ---: | --- |
| Historical tickets | 1,000 | Searchable history; classifier baseline training |
| Validation inputs | 100 | Validate the fixed policy before test scoring |
| Test inputs | 200 | Held-out scoring with the same policy checksum |
| Knowledge articles | 48 | 36 Approved, 4 Draft, 8 Deprecated; access/version gates still apply |
| Taxonomy | 6 categories, 20 subcategories | Supplied labels; unknown remains possible |
| Reviewer evaluation keys | 300 | Scoring only, never a model/prediction input |

The runtime source set contains exactly 1,000 historical records and 48 articles. No validation or test ticket is indexed. Restricted records are excluded before retrieval/display; Normal-only queries are scored in the public-demo evaluation. Historical availability is `resolved_at`, not creation time. KB availability uses its supplied review date. KB is environment-neutral; ticket environment filters still apply. A ticket-status filter affects historical tickets, because article approval is a separate concept.

The importer does not expose held-out categories, causes, duplicate group IDs, reviewer answers or outcome timestamps to prediction. All historical outcomes, approvals, people-free reports and timing fields are simulated. `Resolved` does not imply `resolution_success=true`; historical notes are evidence only. In this supplied corpus, recommendation steps come from applicable Approved KB articles.

Offline classifier training uses only Normal, Historical, Resolved rows available at intake. Local probabilities are adjusted using validation-bin observations only after the calibration timestamp and only for a matching corpus/taxonomy. Earlier evaluation tickets stay uncalibrated. The original baseline remains a separate comparison; a historical-only snapshot is written under ignored `backend/artifacts/` for inspection. Validation labels calibrate confidence; test labels and reviewer answers never enter the predictor. The temporal availability assumption for validation annotations is documented in the classification design.

## Persistence and API contracts

| Table | Stored information |
| --- | --- |
| `sessions` | Token digest, session ID, expiry |
| `tickets` | Redacted intake, context, cohort and lifecycle timestamps |
| `analyses` | Immutable application-level input/evidence/output snapshots and diagnostic answers |
| `feedback` | Valid target, verdict, optional redacted comment and time |
| `outcomes` | Resolve/reopen event, verification note, simulated flag and time |
| `idempotency` | Session/key, request fingerprint, original response |
| `evidence_sources` | Versioned source JSON, tsvector, optional vector/model |
| `schema_migrations` | Applied migration name and checksum |
| `classification_budgets` | Shared daily conservative token reservations, committed independently of analysis writes |

JSONB preserves complete snapshots; generated relational keys and composite foreign keys prevent cross-session ticket/analysis links. Session writes use a PostgreSQL transaction and advisory lock, making concurrency and retry handling atomic. Sources have GIN text and HNSW vector indexes; current filtered ranking is designed for the supplied corpus, not a million-record scale claim.

| Route | Purpose |
| --- | --- |
| `POST /api/v1/sessions` | Create a synthetic-demo session |
| `POST /api/v1/tickets` | Create a ticket; immutable manual/assisted cohort |
| `GET /api/v1/tickets`, `GET /api/v1/tickets/{id}` | List/read this session's tickets |
| `POST /api/v1/tickets/{id}/context` | Update application/version/environment/impact/urgency without rewriting old analyses |
| `POST /api/v1/tickets/{id}/analyses` | Analyze with filters and optional yes/no/unknown diagnostic answers |
| `GET /api/v1/tickets/{id}/analyses` | Read saved analysis history |
| `GET /api/v1/search` | Manual lexical search; no model call |
| `POST /api/v1/analyses/{id}/feedback` | Useful, incorrect or unresolved feedback on a classification/match/path |
| `GET /api/v1/taxonomy` | Category/subcategory definitions for analyst review |
| `GET/POST /api/v1/analyses/{id}/classification-reviews` | Separate confirmed/corrected/needs-information analyst decisions |
| `POST /api/v1/tickets/{id}/outcomes` | Verified resolution or reopening |
| `GET /api/v1/analyses/{id}/audit` | Authorized JSON evidence/history export |
| `GET /api/v1/metrics?simulated=true` | Manual/assisted completion and MTTR comparison |
| `GET /health`, `/docs` | Service health and generated API documentation |

All ticket/analysis/event endpoints require `Authorization: Bearer ...`. Mutation routes except session creation require `Idempotency-Key` (8–100 characters). The typed request models are in `backend/ticket_api/models.py`; route behavior is in `main.py`. Date filters are inclusive UTC dates. The prototype lists all tickets in its short-lived session; enterprise-scale pagination is future work.

## Priority and resolution metrics

| Impact / urgency | High | Medium | Low |
| --- | --- | --- | --- |
| High | P1 | P2 | P3 |
| Medium | P2 | P3 | P4 |
| Low | P3 | P4 | P4 |

Ticket creation requires only title and description. An expandable optional section holds business
context, application/version/environment, support group, and handling cohort. Users do not choose
priority, impact, or urgency during creation. Business context can describe affected users, blocked
work, workarounds, and deadlines.

The existing structured AI classification request also extracts suggested impact and urgency from
current incident facts, with exact ticket excerpts. Retrieved evidence helps interpret the service;
another incident's severity is not copied. The server validates excerpts and applies the matrix above.
The analysis records the suggested levels, excerpts, provenance, and human-review requirement.
Confirmed impact/urgency in the later context form take precedence. Missing facts, an unavailable
provider, or an exhausted classification budget leave priority null and request clarification. No
separate priority API call is made. Model interpretations remain uncalibrated suggestions requiring
analyst review; excerpt matching establishes provenance, not semantic correctness. Old analysis
snapshots remain unchanged when context is updated.

MTTR is the mean of latest verified resolution minus original ticket creation for completed tickets in the selected simulated/observed cohort. Reopened/open tickets are excluded; total and resolved counts remain visible. The comparison is `(manual MTTR - assisted MTTR) / manual MTTR × 100` and remains null without both cohorts or a nonzero manual baseline. Feedback never sets resolution time. Descriptive simulated differences are not evidence of real productivity savings.

## Configuration, access and tradeoffs

- `DATABASE_URL` is mandatory in hosted mode. Only explicit `APP_MODE=demo` permits disposable memory storage, and the UI displays that limitation.
- `NEXT_PUBLIC_API_BASE_URL` is the only frontend configuration. Database credentials and `OPENAI_API_KEY` remain in Render secrets. No secret key is provided by the brief or committed here.
- Optional `OPENAI_MODEL` defaults to `gpt-4.1-mini`; availability depends on the account. Set `ENABLE_EMBEDDINGS=true` only after running the explicit embedding seed command. No live paid model calls were needed for local verification.
- The PostgreSQL `ticket_api` role can perform application CRUD and read evidence, but cannot modify schema/evidence. Browser `anon`/`authenticated` roles have no access. API ownership checks enforce the demo-session boundary; the server role itself is trusted.
- Regex masking is best effort. This deployment is for synthetic/deidentified demonstration data. Real enterprise use needs verified identity/RBAC, retention management, rate limits, monitoring and organizational data review.
- Session access expires after 24 hours; expiry does not automatically delete audit rows. Set an agreed retention policy before long-term hosting. Clearing browser storage loses that session's token.
- Local validation-bin estimates apply only to the synthetic corpus. No production-calibrated confidence, guaranteed latency, free API usage or automatic correctness is claimed. OpenAI self-confidence remains uncalibrated; resolution output is bounded by source selection.

## Five-person ownership

Names for the five roles can be assigned by the team; existing personal branches `akhil` and `devyansh` remain unchanged.

| Member | Main ownership | Files / handoff | Acceptance evidence |
| --- | --- | --- | --- |
| M1 — UI and Cloudflare | Design, responsive layout, component styling, BoardUI identification, frontend deploy | `frontend/src/app`, `components/ui`, static hosting | Accessible desktop/mobile layout and correct public API URL |
| M2 — Integration and QA | Typed API client, feedback/outcome/audit flows, error states, browser tests | `frontend/src/lib`, `frontend/e2e` | Full assisted/manual flows against the API |
| M3 — API and Render | Schemas, sessions, idempotency, lifecycle, metrics, runtime database access | `backend/ticket_api/main.py`, `models.py`, `storage.py`, `render.yaml` | Isolation, concurrency, persistence and outcome tests |
| M4 — AI and retrieval | Ranking, baseline, provider, evidence/diagnostic/version gates, priority | `analysis.py`, `baseline.py`, `provider.py`; SQL ranking with M3 | Supported complete steps or explicit abstention; no invented actions |
| M5 — Data, Supabase and evaluation | Import, migration, source reviews, split integrity, scoring, examples | `backend/scripts`, `backend/data`, `data/supplied`, `db`, `eval` | Reproducible validation/test reports and migration checks |

M3/M5 review schema changes together; M3/M2 review API changes; M4/M5 review data and policy changes. All members own tests for their changes. Follow `docs/git-workflow.md`: personal branches → `working` → verified `main`. Every commit in this implementation uses `git commit -S`.

For setup and hosting, see [DEPLOYMENT.md](DEPLOYMENT.md). For measured results and worked examples, see [evaluation-report.md](evaluation-report.md) and [examples.md](examples.md). Historical proposals remain available with their old assumptions clearly marked.
