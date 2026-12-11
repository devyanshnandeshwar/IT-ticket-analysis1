# Evaluation report

Measured locally on the supplied synthetic dataset. No live OpenAI/embedding calls or hosted performance tests were performed.

The fixed policy is validated before test scoring; its code-and-corpus checksum is stored in every report. Scores below are for Normal-access inputs only. Restricted inputs are excluded rather than exposing their evidence.

| Mode / split | Scored queries | Subcategory macro-F1 | Naive Bayes macro-F1 | Priority accuracy | Duplicate Recall@5 | Root-cause Recall@5 | Abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| validation | 95 | 1.000 | 1.000 | 1.000 | 0.980 | 0.687 | 0.453 |
| test | 171 | 0.994 | 0.994 | 1.000 | 0.954 | 0.629 | 0.456 |
| validation-postgres | 95 | 1.000 | 1.000 | 1.000 | 0.914 | 0.627 | 0.453 |
| test-postgres | 171 | 0.994 | 0.994 | 1.000 | 0.908 | 0.550 | 0.456 |

## What was measured

- Training: only Normal, Historical, Resolved records. Fitting at each query time excludes future-resolved history. Local confidence uses 57 later validation labels and is unavailable before the final calibration timestamp. Test labels and reviewer keys never enter prediction.
- Retrieval: strict duplicate relevance uses the supplied nonempty duplicate group; broader similarity uses root-cause identity. Both require authorized history available at intake and matching application/environment.
- PostgreSQL test duplicate metrics cover 38 queries with positives; 133 have no eligible positive. Recall@5 is retrieved positives divided by all eligible positives; it is not Hit@5.
- PostgreSQL test duplicate Hit@5: 1.000; MRR@5: 1.000. Root-cause similarity has 168 queries with positives and 3 without.
- Every emitted step in these runs has an exact source excerpt (citation rate 1.000). This checks traceability, not operational usefulness.
- PostgreSQL full-text and memory token matching are different baselines. Their results are reported separately. The optional vector SQL path is integration-tested with a synthetic unit vector; this is not an embedding-quality evaluation.
- Validation excludes 5 Restricted queries; test excludes 29. No restricted source is shown to the public-demo analyst.

## PostgreSQL test scenario slices

| Primary scenario | Queries | Recommendation abstention |
| --- | ---: | ---: |
| clarification needed | 18 | 1.000 |
| failed prior attempt | 18 | 0.278 |
| knowledge gap | 7 | 1.000 |
| known incident follow-up | 38 | 0.395 |
| routine | 87 | 0.345 |
| unseen cause | 3 | 1.000 |

## Hybrid classification

The classifier trains on 912 visible historical records when all history is available. A five-bin empirical confidence policy and a routing threshold are fitted using 57 Normal validation tickets created after the final historical resolution. Earlier tickets use only their available history and receive uncalibrated probabilities. The replay assumes validation labels were available by the final validation timestamp; their actual annotation timestamps are not supplied.

PostgreSQL test: category macro-F1 0.994; subcategory macro-F1 0.994; classification review rate 23.4%. Of 131 locally supported predictions, 0 were incorrect. This is a descriptive result on reused synthetic test data, not a prospective accuracy guarantee.

OpenAI was disabled for these runs. Local and hybrid routing therefore share predictions; uncertain cases remain flagged for analyst review. Live OpenAI-only and hybrid comparisons require explicit paid evaluation and have not been measured. Confidence-bin statistics (separated by confidence type), error cases, routes and token usage are included in the JSON artifacts.

- Observed classification error: `INC0101161` expected `Entitlements`, predicted `Issue tracking`.

Known-incident follow-ups intentionally share event identity with history; that slice is not a measure of generalization to new outages. The unseen-cause slice has only three Normal-access cases and is too small for broad claims.

## Limitations and MTTR

The inputs are templated and their application names strongly identify subcategories. High classification scores are not evidence of enterprise readiness. Diagnostic follow-up answers from the reviewer key are never silently supplied to the predictor. Some applicable scenarios still abstain when lexical retrieval or version evidence is insufficient.

Live OpenAI accuracy, production confidence calibration, multilingual quality, external load and hosted latency remain unmeasured. A fresh independently labelled challenge set is still needed. No end-to-end latency claim is made from the local analysis timers. An analyst must judge usefulness and permissions before applying any step.

Historical handling modes and timestamps are simulated and deliberately do not encode an AI speed benefit. Runtime MTTR uses separately verified events in each session, separates simulated from observed outcomes, and reports unresolved counts. A real counterbalanced analyst exercise is needed to estimate productivity savings.

Reproduce with `python -m backend.scripts.evaluate --split validation`, then `--split test`. For the hosted retrieval implementation, set a seeded `DATABASE_URL` and add `--postgres` to both commands. The JSON files in `eval/hosted/` contain per-query results, denominator counts and policy checksums.
