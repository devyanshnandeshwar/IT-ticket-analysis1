# Historical hybrid classification benchmark

The live API now uses [provider intake before retrieval](ARCHITECTURE.md). This page describes the earlier classifier retained for offline comparisons.

Implemented for the agreed FR-01/FR-05 improvement. The existing classification output remains in each immutable analysis snapshot. Priority still comes from the impact/urgency matrix; resolution safeguards remain independent.

## Decision flow

1. Load the frozen classifier artifact once. Predict from the shared title/description intake contract; never train during requests. A future artifact or mismatched active corpus causes local-model abstention. No validation/test tickets or reviewer answers are training inputs.
2. Produce normalized class probabilities and compare the top label with the highest-ranked eligible historical/approved-KB evidence.
3. Apply artifact calibration/acceptance only when its feature/taxonomy/corpus contracts and availability times match. Category acceptance is separate from resolution-evidence confidence. The current frozen baseline is uncalibrated and always requires review.
4. Otherwise, request one structured OpenAI classification if explicitly configured and within budget. Send only allowlisted ticket fields, the taxonomy definitions/exclusions and at most five short evidence excerpts. Classification does not depend on an available resolution article.
5. Validate the taxonomy pair, source IDs and exact ticket excerpt. Refusal, incomplete/invalid output, timeout or exhausted budget leaves the local suggestion flagged for review. Unknown information remains unknown. OpenAI predictions always require analyst review until their confidence is independently calibrated.
6. The analyst confirms, corrects or requests information. Reviews are appended separately; original predictions, priority, ticket state and resolution timestamps are unchanged. Corrections do not silently retrain the classifier.

## Confidence and thresholds

`backend/data/taxonomy.json` defines the 20 supplied category/subcategory pairs. Its explanatory definitions/exclusions are implementation assumptions for team review, not additional ground-truth labels supplied by HCLTech.

Run `python -m backend.scripts.audit_splits`, then `python -m backend.scripts.train_classifier` for the current offline experiment. The original CSV partitions remain 1,000/100/200 because grouped 900/200/200 quotas are infeasible. The 912 accessible historical examples contain 19 labels; Payroll has no eligible training history. Each accessible label also lacks enough independent groups for valid nested cross-validation and calibration. No candidate is promoted, and no acceptance threshold is selected.

The serving default is `backend/data/classifier.json`, a safe JSON Naive Bayes snapshot trained on the same intake text used in inference. Optional `CLASSIFIER_ARTIFACT` selects a trusted local candidate bundle; checksums do not make untrusted joblib files safe. Experimental logistic/SVM artifacts and complete metadata are under the ignored `backend/artifacts/retraining/` directory. The uncalibrated SVM shadow model has no probability-serving path.

For a future eligible dataset, calibration uses held-out grouped predictions within training, and threshold selection uses independent, chronologically eligible validation labels only. Acceptance retains the existing minimum of 20 validation examples and a 95% Wilson precision lower bound of at least 0.90. Current data has only nine independent label/time-eligible validation examples, so accepted count is zero and accepted precision is unavailable. Test results never select a threshold or candidate.

The previous `calibrate_classifier` CLI and `classification_policy.json` are legacy experimental artifacts. Their validation bins do not calibrate the new frozen bundle. See the [implementation report](classifier-rag-implementation.md) for current cohort distributions, both macro-F1 conventions, confidence diagnostics, reproduction, rollback and unavailable checks.

Returned confidence types distinguish uncalibrated local probability, uncalibrated OpenAI self-report, unavailable confidence, and grouped calibrated probability only when a future artifact actually meets that contract. The legacy validation-bin estimate remains available solely for explicitly constructed legacy fixtures. `automatic_accepted`, `requires_review`, and `resolution_evidence_confidence` are separate fields; a category prediction does not establish a supported fix. Every resolution path still requires human review.

## OpenAI configuration and cost controls

Apply migration 003 before enabling paid classification. On Render set:

```dotenv
ENABLE_OPENAI_CLASSIFICATION=true
OPENAI_CLASSIFICATION_MODEL=YOUR_ACCOUNT_SUPPORTED_STRUCTURED_OUTPUT_MODEL
CLASSIFICATION_DAILY_TOKEN_BUDGET=100000
# Optional; only set an effort supported by your selected model.
OPENAI_CLASSIFICATION_REASONING_EFFORT=low
```

Also provide `OPENAI_API_KEY` as a backend secret. No live model has been benchmarked for this feature; choose an account-supported low-cost model using the evaluation below. An explicit model and positive token budget are required. Defaults disable paid classification. Resolution generation now requires the separate `ENABLE_OPENAI_RESOLUTIONS=true` flag; approved extractive resolution steps remain the default. Embeddings remain independently optional.

Each classification has no SDK retries, a 20-second timeout, at most 1,200 output/reasoning tokens and a 24,000-byte prompt/schema limit. Daily reservations conservatively use prompt UTF-8 bytes plus output/envelope allowance. On a valid, completed response with consistent provider usage, the service releases the unused portion against the original UTC day. Failed requests and requests without usable usage retain the full reservation. The analysis audit records the reservation, reported usage and model identity.

PostgreSQL reservations are shared across workers/sessions and survive an analysis rollback. They use a short separate database connection to avoid deadlocking a fully occupied application pool; allow connection headroom above the five application connections. The memory demo budget resets on restart. This cap applies only to classification, not optional embedding/resolution calls or other applications using the key. Convert the token cap to a spending allowance using the chosen model's actual current prices; it is not a dollar billing guarantee.

## APIs and analyst review

- `GET /api/v1/taxonomy`: session-authorized label definitions.
- `POST /api/v1/analyses/{id}/classification-reviews`: `decision` (`confirmed`, `corrected`, `needs_information`), `note`, and category/subcategory only for a correction. Requires an idempotency key.
- `GET /api/v1/analyses/{id}/classification-reviews`: review history scoped to the owning session.
- Existing audit export includes the original prediction and review events with predicted/confirmed labels. Generic Useful feedback is distinct from an explicit confirmation.

The Next.js classification card displays route, confidence type, supporting IDs/excerpt and review status. The review form validates category/subcategory choices and reloads saved decisions.

## Evaluation

Run the normal validation/test commands in `DEPLOYMENT.md`. Reports now include category/subcategory macro-F1, review rate, accepted errors, confidence bins by type, error cases and API usage. `--classification-mode local` provides a local-only comparison. Offline hybrid calls no provider.

For an explicitly authorized paid experiment, configure the variables above, then run validation before test with identical model/configuration:

```bash
python -m backend.scripts.evaluate --split validation --classification-mode openai --allow-paid-api --max-live-calls 100
python -m backend.scripts.evaluate --split test --classification-mode openai --allow-paid-api --max-live-calls 200
```

Use `--classification-mode hybrid` to compare selective routing. The process call limit and daily token cap both apply. Any cap/failure leaves fallback rows; inspect routes and usage before treating a run as a full OpenAI comparison. Prefer a dedicated test key/database. No paid runs were performed during implementation. HTTP-mocked SDK tests establish request/validation behavior, not model quality.

Still required before production confidence claims: an independently labelled challenge set, a live local/OpenAI/hybrid comparison, analyst usefulness review, and the separate counterbalanced MTTR study. An LLM judge and fine-tuning are not enabled.
