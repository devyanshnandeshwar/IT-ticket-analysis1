# Evaluation report — balanced synthetic v2

Measured locally on 2026-12-11 using the revised corpus and memory lexical retrieval. No live OpenAI, embedding, PostgreSQL, or hosted quality measurement was run for v2. Historical v1 results are preserved in [evaluation-report-v1.md](evaluation-report-v1.md) and `eval/hosted/`.

| Split | Normal-access queries | Subcategory macro-F1 | Priority accuracy | Duplicate Recall@5 | Root-cause Recall@5 | Recommendation abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation | 95 | 0.958 | 1.000 | 0.901 | 0.689 | 0.463 |
| Test | 176 | 0.942 | 1.000 | 0.822 | 0.747 | 0.500 |

## Interpretation

- Complete splits remain balanced by subcategory and priority. Normal-access scoring excludes 5 Validation and 24 Test rows; this filtered cohort is not perfectly balanced.
- Test category macro-F1 is 0.994. Subcategory performance is lower because independent split wording and shared applications remove easy shortcuts. Scores on different dataset versions are not a controlled model comparison.
- The local Naive Bayes baseline and offline hybrid route share predictions here. Application-only subcategory lookup scores 15% on Validation and 8.5% on Test, compared with 100% on both v1 splits.
- Every classification requires review: no threshold met the unchanged validation reliability criterion. Zero automatically accepted mistakes is not evidence of perfect accuracy because zero classifications were accepted.
- Calibration still uses 912 visible historical tickets and 57 later Normal validation cases. Annotation availability timestamps are assumed, not observed. Threshold selection and bin fitting share the same small validation subset.
- Duplicate metrics cover 38 Test queries with eligible historical positives. Hit@5 and MRR@5 are both 1.000. A known-incident follow-up is not independent new-outage generalization.
- Root-cause metrics cover 136 Test queries with eligible positives; 40 have none. Eligibility requires matching workspace/environment, access, and time. The application redesign changes this denominator, so do not attribute the change in recall solely to retrieval quality.
- Every emitted step has an exact citation (rate 1.000). This establishes source matching, not correctness or operational usefulness.

## Test scenario slices

| Primary scenario | Queries | Recommendation abstention |
| --- | ---: | ---: |
| clarification needed | 18 | 1.000 |
| failed prior attempt | 18 | 0.444 |
| knowledge gap | 7 | 1.000 |
| known incident follow-up | 38 | 0.421 |
| routine | 75 | 0.253 |
| unseen cause | 20 | 1.000 |

All 20 unseen-cause queries withhold resolution recommendations; this is a small authored challenge suite, not an independent safety guarantee. Failed-prior-attempt and routine cases still require human assessment: emitting or withholding a path alone is not a usefulness score.

## Reproduction and limits

Run `python -m backend.scripts.calibrate_classifier`, then `python -m backend.scripts.evaluate --split validation`, then `python -m backend.scripts.evaluate --split test`. Outputs are in `eval/synthetic-v2/`. Each report records the dataset version, manifest hash, policy/corpus hash, per-case results and exclusions. Test scoring requires a matching validation fingerprint; the fingerprint includes the raw-data manifest.

The [dataset improvement report](dataset-v2-report.md) documents the data contract, quality checks and reproduction. Exact-string separation does not eliminate semantic/template dependence. All examples, labels, source approvals and lifecycle timings are synthetic; test content was authored and inspected during development. No real analyst feedback, verified enterprise resolution, or manual-versus-assisted MTTR improvement has been measured. Live-model accuracy, production confidence, multilingual quality and v2 PostgreSQL behavior remain unmeasured.
