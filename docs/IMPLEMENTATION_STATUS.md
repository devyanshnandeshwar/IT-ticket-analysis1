# Verification record

Checked on 27 December 2026 from fork commit `dcae20d`.

| Check | Result |
| --- | --- |
| Backend suite | 146 passed on Python 3.13 with a disposable pgvector PostgreSQL 17 database. The FastAPI test client emitted one dependency deprecation warning. |
| Database setup | Migrations 001 through 004 applied. Seeding activated 1,178 synthetic sources without embeddings. |
| Offline replay | Validation and test completed against both memory and PostgreSQL. See the [evaluation report](evaluation-report.md). |
| Frontend | Next.js production build and TypeScript check passed. The build exports `/` and `/workspace/`. |
| Browser | Ten repository workflows and one screenshot workflow passed in Chrome against the deterministic local provider. |
| Hosted endpoints | The public landing page returned HTTP 200. The Render health endpoint reported PostgreSQL storage and a configured provider. |

The [Playwright suite](../frontend/e2e/workflow.spec.ts) captures classification review, mobile knowledge search, and metrics in `frontend/test-results/`. The fresh landing and queue images show the interactive home page and a synthetic ticket found by error code. [Screenshots](../screenshots/)

The hosted check covered availability and health. It did not run a live model call, verify the deployed commit, or write a hosted ticket.
