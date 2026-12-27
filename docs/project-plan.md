# Five-person project handoff

The fork `devyanshnandeshwar/IT-ticket-analysis1` is the integration and deployment repository. Its `main` branch drives the hosted demo. [ARCHITECTURE.md](ARCHITECTURE.md) describes the implemented design and contracts. [DEPLOYMENT.md](DEPLOYMENT.md) contains runnable setup commands.

## Team responsibilities

| Member | Owns | Immediate handoff / acceptance |
| --- | --- | --- |
| M1: UI and Cloudflare | Next.js shell, Tailwind/shadcn styling, responsive behavior, Astryx landing page and queue controls | Review the rendered desktop/mobile UI; configure Pages root `frontend`, output `out`, and API URL |
| M2: Integration and QA | Typed API calls, analysis history, diagnostics, feedback, outcomes, exports, browser tests | Run Playwright; repeat assisted/manual workflows against hosted endpoints |
| M3: API and Render | Session scoping, schemas, transactions, lifecycle, metrics, runtime SQL access | Configure Render secrets/CORS; verify restart persistence and session isolation |
| M4: AI and retrieval | Classification, priority, ranking, model adapter, evidence/version/diagnostic gates | Review policy and prompt; optionally enable/evaluate a provider and embeddings with the agreed budget |
| M5: Data, Supabase and evaluation | Supplied CSVs, importer, migrations, seed, split integrity, baseline/evaluation | Apply migrations with admin credentials, seed sources, create runtime login, review evaluation and examples |

The rows describe responsibilities. The [Git workflow](git-workflow.md) covers how to bring changes into the fork.

## Implemented workstreams

1. **API and data:** durable PostgreSQL records, idempotent writes, source snapshots, scoped feedback/audit, original creation time, resolve/reopen events and separate manual/assisted cohorts.
2. **AI and evidence:** historical/KB retrieval, optional model/embedding adapter, exact source steps, approval/version/diagnostic checks, uncertainty, failure/workaround warnings, no automatic remediation.
3. **Frontend:** create/select tickets, update context, analyze/answer questions, inspect citations/history, rate results, record outcomes, search manually, export audit and compare MTTR.
4. **Dataset/evaluation:** original split boundaries, Normal-only access, historical availability cutoffs, independently supplied duplicate/root-cause labels for scoring only, baseline training and validation/test reports.
5. **Delivery:** static export, Render blueprint, Supabase migrations, locked dependencies, CI and browser tests.

## Demo handoff

- Use the existing services in [Relay hosting](RELAY_HOSTING.md). Confirm the active corpus and API configuration before changing either.
- Run the [demo walkthrough](demo-walkthrough.md) with synthetic inputs and verify the manual and assisted paths.
- Keep synthetic benchmark scores separate from hosted provider quality and observed resolution time. See the [evaluation report](evaluation-report.md).
