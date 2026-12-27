# Relay architecture

Relay runs from `devyanshnandeshwar/IT-ticket-analysis1` on the `main` branch. Cloudflare Pages serves the static Next.js frontend. The browser calls FastAPI on Render, which uses Supabase PostgreSQL and the configured server-side provider. [Hosting configuration](RELAY_HOSTING.md)

## Frontend

The [landing page](../frontend/src/app/page.tsx) uses Astryx for the interactive workflow and starts or resumes a demo session. The [workspace](../frontend/src/app/workspace/page.tsx) serves the queue, intake form, knowledge search, and resolution metrics at `/workspace/`. Queue filters operate on the tickets returned for the current session. The typed API client sends the session bearer token and a write's idempotency key. The dashboard also subscribes to the shared budget stream. [API client](../frontend/src/lib/api.ts) · [Budget component](../frontend/src/components/budget-bar.tsx)

## Assisted analysis and manual search

```mermaid
flowchart TD
    W[Next.js workspace] --> API[FastAPI]
    API --> T[Save session ticket and redacted context]
    T --> I[Assess the current ticket]
    I -->|Supported| R[Search evidence available at intake]
    I -->|Invalid, unclear, or provider unavailable| H[Return for analyst review]
    API -->|Manual lexical search| R
    R <--> D[(Active evidence corpus)]
    R --> G[Check source and diagnostic conditions]
    G --> H
    H --> A[Save analysis and source snapshots]
    W --> E[Classification decisions, feedback, and verified outcomes]
    E --> D
```

1. Creating a ticket stores the intake fields. Running analysis invokes the configured structured provider for eligible tickets. The API checks the taxonomy and cited ticket facts. It derives priority from impact and urgency, including grounded inferred values when available.
2. Retrieval starts only when assisted intake returns a supported scope. A provider failure, refused response, or exhausted budget leaves the ticket for analyst review. Manual lexical search uses a separate route and stays available without a model.
3. Retrieval applies visibility, original intake time, and known applicability constraints before ranking candidates. Memory uses lexical scoring and PostgreSQL uses full-text search. The versioned policy can use compatible embeddings for dense or fused ranking. Similarity ranks candidates and does not confirm incident identity.
4. Relay checks approval, permission, version, required terms, and diagnostic conditions before recommending steps. The optional diagnostic call checks conditions against numbered facts. The optional resolution call can select existing source steps. The API checks for complete procedures and copies their text and exact citations.
5. The analyst confirms or corrects the classification and rates matches or resolution paths. A separate outcome with a verification note records resolution. Reopening preserves the original creation time and excludes the ticket from mean time to resolve until it is resolved again.

The frozen Naive Bayes model is used by offline evaluation. The hosted assisted path requires validated provider intake. [Intake and classification](HYBRID_CLASSIFICATION.md) · [Analyzer](../backend/ticket_api/analysis.py) · [Retrieval](../backend/ticket_api/retrieval.py)

## Storage and evidence

| Data | What PostgreSQL stores |
| --- | --- |
| Sessions and tickets | Session-token digests, expiry, redacted intake, and lifecycle timestamps |
| Analyses | Input, filters, diagnostics, retrieved snapshots, result, and provider metadata |
| Review and outcomes | Classification decisions and feedback, verification notes, and reopen events |
| Retry records | A per-session idempotency key, request fingerprint, and original response |
| Evidence | Source versions, text indexes, optional vectors, and the active corpus pointer |
| Migrations and budget | Applied migration checksums and shared daily intake and diagnostics usage |

The bundled v2 corpus has 1,000 historical tickets and 178 knowledge records derived from 48 original articles. It spans four fictional workspaces. The 100 validation and 200 test inputs and their scoring keys stay outside the runtime corpus. Historical records become available at resolution time. Migration 004 and the seed command activate an entire source snapshot in one transaction. [Runtime manifest](../backend/data/supplied/manifest.json) · [Versioned evidence migration](../db/migrations/004_versioned_evidence.sql)

## API reference

The routes below use the `/api/v1` prefix. Every route except session creation requires the session bearer token. Ticket, analysis, and review writes require an `Idempotency-Key` of 8 to 100 characters. A repeated write returns its recorded response. A changed payload under the same key returns HTTP 409. Requests for another session's records return HTTP 404.

| Method and route | Purpose |
| --- | --- |
| `POST /sessions` | Create a 24-hour demo session |
| `GET /taxonomy` | Read supported categories and subcategories |
| `GET /budget` | Read the shared provider budget. Add `?stream=true` for server-sent events. |
| `GET`, `POST /tickets` | List session tickets or create one |
| `GET /tickets/{id}` | Read the ticket and its context |
| `POST /tickets/{id}/context` | Update an open ticket without rewriting prior analyses |
| `GET`, `POST /tickets/{id}/analyses` | Read prior analyses or analyze an open assisted ticket |
| `GET /search` | Search evidence without model calls |
| `GET`, `POST /analyses/{id}/classification-reviews` | List or save an analyst decision |
| `POST /analyses/{id}/feedback` | Rate evidence, classification, or a resolution path |
| `POST /tickets/{id}/outcomes` | Verify resolution or reopen the ticket |
| `GET /analyses/{id}/audit` | Export the analysis and its review history as JSON |
| `GET /metrics?simulated=true` | Read cohort totals, verified resolutions, and mean time to resolve |

The API also exposes `/health` and FastAPI's interactive `/docs`. See the [route definitions](../backend/ticket_api/main.py) and [request models](../backend/ticket_api/models.py).

## Demo boundaries

Session tokens isolate demo workspaces. Expiry blocks access after 24 hours. The browser holds the session token and public API address. Database credentials and provider keys belong on the API host. The project uses synthetic or deidentified tickets and requires an analyst to verify a resolution. The reported timing cohorts describe recorded outcomes. They do not establish whether assisted work saves time.
