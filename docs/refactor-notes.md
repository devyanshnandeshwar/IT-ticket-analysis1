# ECC refactor — 2026-12-11

Refactored `codex/balanced-dataset-v2` in `devyanshnandeshwar/IT-ticket-analysis1` using ECC's Python patterns, dead-code cleanup and verification workflow. The refactor starts at commit `bfdb3f0` and keeps application behavior intact.

## Changes

- `backend/ticket_api/retrieval.py` owns evidence eligibility, retrieval configuration, corpus fingerprints, embedding validation and in-memory ranking. Storage adapters retain persistence and their existing search interface.
- `backend/ticket_api/taxonomy.py` owns taxonomy loading/validation and shared hashing. Frozen artifacts no longer import the classifier to validate their taxonomy, removing that circular dependency.
- `backend/scripts/classifier_metrics.py` owns classification scoring, confidence bins and acceptance statistics. Wilson intervals share one implementation. Training retains model selection, fitting and packaging.
- Frozen classifiers use one constructor for empty/abstaining predictions, preserving corpus/time guards and response fields.
- Existing helper import paths remain available through explicit re-exports. Tests patch retrieval policy at its new owner. Evaluation fingerprints and future training metadata include the extracted modules.
- Removed an unused import and formatted the refactored Python code. No runtime dependency was added.

## Verification

- Full backend baseline: 74 passed, 8 PostgreSQL tests skipped.
- Refactored backend: 83 passed, 8 PostgreSQL tests skipped; nine added contract cases cover configuration precedence, candidate bounds, unknown predictions, empty cohorts and acceptance denominators.
- Full analysis outputs are identical before/after for all 271 accessible validation/test tickets, including predictions, confidence, ranked evidence, citations, recommendations and clarification questions. A fixed Python hash seed makes floating-point operation ordering reproducible for this comparison.
- An isolated training run reproduces the saved model payload and classification report, including per-class results, probabilities and confidence statistics. Only measured latency and code-provenance hashes differ.
- Emitted PostgreSQL statements/parameters match the prior implementation in five filter/vector configurations; no database was contacted. PostgreSQL execution remains unverified locally.
- Ruff lint and formatting checks, Python compilation, whitespace checks and changed-source secret-pattern checks pass.
- Frontend build/type checks and coverage measurement were not rerun: no frontend source changed and coverage tooling was not installed. Local target acceptance applies; deployment acceptance is not part of this refactor.

The existing Starlette/httpx test-client deprecation warning remains. The frozen artifact and historical evaluation files remain unchanged: their recorded hashes identify the code that originally trained the model. A future retraining run records the new training and metric-module hashes.

## Reproduce

From the branch checkout, with its development requirements installed:

```bash
TEST_DATABASE_URL= python -m pytest backend/tests -q
python -m compileall -q backend
ruff check backend/ticket_api/storage.py backend/ticket_api/retrieval.py backend/ticket_api/taxonomy.py backend/ticket_api/classification.py backend/ticket_api/frozen_classifier.py backend/scripts/train_classifier.py backend/scripts/classifier_metrics.py backend/tests/test_refactor_contracts.py
ruff format --check --line-length 100 --config "format.quote-style='single'" backend/ticket_api/storage.py backend/ticket_api/retrieval.py backend/ticket_api/taxonomy.py backend/ticket_api/classification.py backend/ticket_api/frozen_classifier.py backend/scripts/train_classifier.py backend/scripts/classifier_metrics.py backend/tests/test_refactor_contracts.py
```

No model promotion, dataset repartitioning, migration, deployment or main-branch change is included. Roll back by reverting this refactor commit; model weights, corpus configuration and database schema need no rollback.
