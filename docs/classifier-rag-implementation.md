# Classifier retraining and retrieval implementation — 2026-12-11

This report records the frozen-model experiments. The current fork runs [provider intake](HYBRID_CLASSIFICATION.md) for live analysis and uses the frozen classifier in the [offline evaluation](evaluation-report.md).

Implemented locally on `codex/balanced-dataset-v2`, preserving the existing uncommitted dataset/frontend/documentation work. The initial implementation was kept local; the later fork publication is recorded below. No deployment or running-database change was performed. The original CSVs, sensitivity flags, timestamps and exposed test IDs were not rewritten by this implementation.

## Split audit and actual allocation

The requested 900/200/200 split is **infeasible under the supplied constraints**. Transitive grouping joins nonempty duplicate/incident IDs, normalized titles/symptoms and identical intake text. The original 1,300 rows form 100 connected components; 20 components cross original partitions. Each accessible historical label has one connected phrase/incident component. Moving individual variants to satisfy quotas would break grouping; reserving all test-connected groups would remove the history needed for learning. Separately, all 50 historical Payroll rows are restricted. They cannot be made training data by changing flags.

The raw allocation therefore remains **1,000 Historical / 100 Validation / 200 Test**, with 50/5/10 rows per subcategory and 250/25/50 per priority. This is a documented infeasibility adjustment, not a claim that the target allocation was achieved. It creates no new unseen benchmark.

| Cohort | Raw rows | Normal-access rows | Notes |
|---|---:|---:|---|
| Historical | 1,000 | 912 | 19 labels × 48 rows; Payroll has zero eligible training rows; 228 rows per priority |
| Validation | 100 | 95 | Exposure retained; training-group overlap reported |
| Exposed test regression | 200 | 176 | All original IDs retained; no test example enters training |
| Independent validation subset | 24 | 19 | No connected group shared with the 912 eligible training rows |
| Independent test subset | 124 | 103 | Same grouping rule; already exposed synthetic subset |
| Recurring-incident validation subset | 76 | 76 | Deliberately evaluated separately from independent tickets |
| Recurring-incident test subset | 76 | 73 | Recurrence can use prior resolved incidents, never future ones |
| Chronological label-eligible validation | 27 | 27 | Intake after training end; excludes unresolved label availability |
| Chronological test | 138 | 138 | Intake after final validation-label availability |

Training labels are available by **2026-05-21T19:02:00+00:00**. The threshold-selection replay boundary is **2026-06-07T18:56:00+00:00**. Only **nine** validation rows are simultaneously independent, accessible, chronologically eligible and have a recorded label-availability time. That is insufficient for a defensible acceptance threshold. No timestamp or label availability was fabricated.

The [split manifest](../eval/retraining/split-manifest.json) contains IDs, original assignments, row/intake/file hashes, connected groups, seed 20261211, grouping rules and exclusions. Every cohort has its own subcategory/priority/access distribution. This is a deterministic audit of this supplied dataset, not a general constrained quota-allocation solver.

## Classifier implementation and results

The shared intake feature function reads **title and description only** and applies the same privacy preparation in training and inference. It excludes appended symptoms, structured application/assignment metadata, gold labels, root causes and outcome fields. TF-IDF candidates use word 1–2 grams and character 3–5 grams; word tokenization preserves negation and complete error codes.

The offline harness implements logistic regression and linear SVM candidates, nested grouped model selection, and sigmoid calibration of the entire pipeline inside training folds. Learned vocabulary/IDF and estimators are fitted inside those folds. On this dataset it **refuses grouped selection and calibration**, because Payroll has no eligible training rows and accessible classes lack independent groups. It does not substitute a row-wise split or calibrate on validation/test. The SVM experimental artifact has margins only; they are never labelled probabilities.

**Selected candidate: none. Serving model: frozen Naive Bayes baseline.** The stronger candidates are saved as experimental shadow artifacts. Their test scores never select a winner or change the acceptance policy. All three models were compared on identical time/access-corrected cohorts; earlier queries that predate the frozen training snapshot are excluded from classification comparison and listed explicitly.

| Classification cohort | Evaluated rows | Baseline macro-F1 | TF-IDF logistic | TF-IDF SVM |
|---|---:|---:|---:|---:|
| validation_regression | 57 | 0.8832 | 0.9500 | 0.9329 |
| exposed_regression | 138 | 0.9467 | 0.9467 | 0.9467 |
| independent_validation | 19 | 0.8167 | 0.9500 | 0.8833 |
| independent_test | 103 | 0.9455 | 0.9455 | 0.9455 |
| chronological_validation | 27 | 0.9000 | 0.9000 | 0.9000 |
| chronological_test | 138 | 0.9467 | 0.9467 | 0.9467 |

These are fixed-20-label macro-F1 scores. The report also includes observed-label macro-F1, evaluated/missing classes and per-class precision/recall/F1/support, so absent evaluation classes are visible. Payroll cannot be learned from this training cohort. Do not compare these numbers directly with the earlier approximately 0.942 result: the feature preparation, temporal cohorts and averaging convention differ.

The application-only majority baseline scores **0.0244** on the corrected 138-row exposed test cohort. Retraining logistic regression after masking application/environment strings and error codes gives **0.9467** there. This suggests those explicit metadata strings do not explain these results; it does not rule out subtler synthetic wording shortcuts.

Acceptance coverage is **0%**, accepted count **0**, estimated accepted precision and its interval **unavailable**, threshold **null**. The existing requirements remain at least 20 validation examples and a 95% Wilson precision lower bound of at least 0.90. Uncalibrated reliability bins/ECE are reported as diagnostics, not calibrated certainty. Genuine calibration and promotion remain blocked by data, not relaxed targets.

The safe JSON default bundle stores preprocessing version, fitted counts/vocabulary, taxonomy, training IDs, code/data hashes, availability times, calibration/acceptance state and environment metadata. Experimental joblib bundles include fitted preprocessing and estimators plus checksums; they must be trusted local artifacts. A checksum detects corruption but cannot make an untrusted pickle safe. Runtime checks feature/taxonomy/environment compatibility, rejects a mismatched active corpus, and never fits a model during requests. Older tickets cannot use a future model. Category prediction, automatic acceptance and resolution-evidence confidence are separate fields. Priority remains the impact/urgency matrix.

## Retrieval implementation and results

Memory retrieval now uses BM25 and optional pinned dense/RRF branches. PostgreSQL retains native full-text/dense/RRF ranking with equivalent activation, access, time, approval, supersession and known-version constraints before candidate limits. A predicted category adds a small ranking hint only. Complete short procedures and exact step/version citations are preserved.

Semantic-only evidence can reach the diagnostic clarification flow, but cannot authorize a procedure without confirmation. Explicit denial, uncertainty and question wording do not confirm a clue. Failed historical resolutions are excluded from fixes; a recognized already-failed intake action is not repeated. Missing context or evidence produces clarification.

Validation compared candidate limits 5/10/20/40. With lexical-only evidence the rankings tie, so the smallest limit (5) is recorded **only for the measured lexical mode and matching corpus**. Explicit experimental dense/fused modes retain their separate default of 20 candidates unless overridden. The saved lexical policy does not silently enable fused serving. `RAG_RETRIEVAL_MODE` is an operator opt-in for experimental retrieval modes.

Both rankers below use identical corrected eligibility filters and actual per-ticket evidence cutoffs. The comparator is the original overlap ranker; PostgreSQL full-text ranking is not mislabelled as BM25. On the 176 accessible exposed test queries, 136 have eligible same-cause history, 38 have duplicate-incident positives and 141 have relevant KB positives. Queries without eligible positives remain in the report but do not receive invented Recall/MRR values.

| Memory ranker | History Recall@5 | History MRR@5 | Duplicate Recall@5 | KB Recall@5 | KB MRR@5 | Search p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| legacy_overlap | 0.7473 | 0.8602 | 0.8224 | 0.9574 | 0.9421 | 11.16 |
| bm25 | 0.8880 | 0.9455 | 0.9474 | 0.9787 | 0.9509 | 5.20 |

The category-hint-aware report supersedes an intermediate measurement where KB MRR slightly declined before the deployed hint was included. Per-query ranked IDs and metrics are retained for inspection; wall-clock latency is a local measurement, not an API or production latency guarantee.

All recommended steps have exact source support, and all emitted paths meet the synthetic cause/applicability checks in this run. Those checks are not independent technical validation of KB correctness. The eight agent-authored challenges cover paraphrase, ambiguity, misleading codes, wrong cause, outdated version, failed attempt, missing environment and unsupported category; **8/8** take the expected review/clarification path. Additional unit regressions cover superseded/unapproved sources, semantic denial, stale corpus/model binding and failed historical outcomes.

Dense and fused **quality metrics were not measured**: no pinned embedding corpus was supplied and no paid embedding calls were made. Embedding contracts pin `text-embedding-3-small`, 1536 dimensions and corpus version. No reranker was added without measured benefit. PostgreSQL behavior/performance remains unexecuted locally; its integration tests are present and skipped here.

## Corpus activation and database boundary

Migration `004_versioned_evidence.sql` stores evidence under `(corpus_version, id)` and adds corpus manifests plus an active pointer. Seeding stages the complete corpus and atomically activates it after completeness checks; previous versions remain stored for rollback. An old v1 ID left in storage is excluded unless it belongs to the activated version. Embedding model/dimension checks apply before semantic ranking. No migration or seed command was run against a database during this task.

The new backend code requires migration 004 and a complete activated corpus before it can use PostgreSQL. Run migrations/seeding only as a separately authorized database operation. Runtime has read-only access to corpus state; it cannot activate or mutate evidence. A corpus activation that does not match the classifier snapshot causes classifier abstention until an appropriate artifact is selected.

## Changed artifacts and reproduction

- `backend/scripts/audit_splits.py`, `train_classifier.py`, `evaluate_retrieval.py`: offline audit/training/evaluation entry points.
- `backend/ticket_api/features.py`, `frozen_classifier.py`, and classification/storage/analysis changes: consistent features, frozen serving and retrieval safeguards.
- `backend/data/classifier.json`, `retrieval_policy.json`: checked-in frozen fallback and validation-selected retrieval configuration.
- `backend/artifacts/retraining/`: ignored local baseline/logistic/SVM bundles, checksums and metadata.
- `eval/retraining/`: split manifest, classifier comparisons, retrieval rankings/metrics and challenges.
- `db/migrations/004_versioned_evidence.sql` and `backend/scripts/seed.py`: prepared versioned-corpus support.
- New regression tests, ML/dev requirements, evaluation fingerprints and backend CI training step. Existing dataset-generation outputs and unrelated frontend edits remain preserved.

From `/home/devyansh/Desktop/HCLTech`, using Python 3.13 and the pinned ML requirements:

```bash
uv pip install --python .venv/bin/python -r backend/requirements-dev.txt
.venv/bin/python -m backend.scripts.audit_splits
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m backend.scripts.train_classifier
.venv/bin/python -m backend.scripts.evaluate_retrieval
TEST_DATABASE_URL= .venv/bin/python -m pytest backend/tests -q
```

Training writes experimental bundles under `backend/artifacts/retraining/`; it never activates a candidate or changes a database. To reproduce the checked-in baseline fallback after a deliberate retraining review, copy `backend/artifacts/retraining/baseline.json` to `backend/data/classifier.json` and restart the local process. `CLASSIFIER_ARTIFACT` can point to a trusted local bundle, but setting it is not evidence that a candidate qualifies for automatic acceptance.

The new audit/training/evaluation reports supersede the old `calibrate_classifier` CLI for this experiment. Its legacy policy helpers and previous files remain for reproducibility; the frozen artifact does not use legacy validation bins to authorize itself. Existing v2 evaluation reports were not overwritten.

## Verification and review

Before the final review fixes, the complete backend suite passed **68 tests with 8 PostgreSQL tests skipped**. TypeScript checking passed. After the review fixes, the sandbox-safe suite passed **63 tests**; this includes the new diagnostic-denial, corpus-binding and retrieval-mode regressions (22 retraining/RAG checks). Compilation, whitespace checks, code-hash validation and deterministic split-manifest reproduction passed.

An initial complete-suite rerun was rejected before execution because automatic approval review had exhausted workspace credits. During the later authorized fork-publication step, approval became available and the prepared fork checkout passed the complete backend suite: **74 passed, 8 PostgreSQL checks skipped**. This includes all review regressions and all 11 FastAPI workflow checks. No database was contacted for that run. No browser production build or end-to-end rerun was performed for this backend-only implementation.

One fresh read-only reviewer found three important issues: uncertain text confirming semantic evidence, failure to bind models to the active corpus, and applying lexical tuning to unmeasured fused mode. Each was reproduced with failing tests and fixed in one pass; the focused review suite now passes. Deferred minor scope: the quota audit is dataset-specific rather than a general solver, and failed-attempt detection recognizes the authored template rather than general natural language.

## Rollback and remaining limits

Keep previous trusted model bundles. Unset `CLASSIFIER_ARTIFACT` to return to the checked-in baseline; restart processes to reload bundles and policy caches. A future authorized database rollback can atomically select a retained corpus version by changing the active pointer, then use its matching classifier artifact. Do not drop corpus rows or reset the repository to undo this work: existing uncommitted work predates this implementation. Review and reverse only these changes if reverting code. The initial temporary diff backup was ephemeral and is not a durable recovery artifact.

No model is approved for production. This dataset lacks eligible historical Payroll examples and enough independent incident/wording groups for valid model selection/calibration. Every test suite remains exposed and synthetic. KB approvals, causes, timestamps and outcomes are simulated; genuine incoming tickets and independent KB review are still needed. Dense/fused quality, PostgreSQL execution and production latency remain outstanding. The complete backend suite subsequently passed during fork publication.

## Supporting material

Adapted the supplied local course's dataset split auditor (transitive group separation and fingerprints), TF-IDF lesson (training-only vocabulary/IDF), ML pipeline lesson (fit/transform separation), hybrid retrieval lesson (separate rank lists/RRF), retrieval-evaluation lab (per-query identical-cohort comparisons), and RAG freshness project (query-time snapshot eligibility). Their repository is `/home/devyansh/Courses/ai-engineering-from-scratch`; no course files were changed.

Library behavior was checked against the primary documentation for [grouped folds](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.StratifiedGroupKFold.html), [calibrated classifier pipelines](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.CalibratedClassifierCV.html), and [trusted model persistence](https://scikit-learn.org/stable/model_persistence.html).

## Fork publication

The user requested all accumulated changes in their fork, `devyanshnandeshwar/IT-ticket-analysis1`. The publication branch is `codex/balanced-dataset-v2`, based on fork main `8d38da22bf84fac93a186c005df130c2f79421a6`. All 67 changed/new project files are included, preserving the fork-specific deployment configuration. Local credentials, ignored model-build files and the separate nested deployment checkout are excluded. Main is unchanged; publication does not deploy or apply database migrations.
