# Offline evaluation on balanced synthetic v2

The 27 December 2026 run used fork commit `dcae20d`. It replayed the same synthetic inputs with memory and PostgreSQL lexical retrieval. The historical classifier ran offline. The harness supplies supported scope to exercise retrieval, so these results do not measure the live provider's intake decisions.

| Store and split | Normal-access inputs | Subcategory macro-F1 | Priority accuracy | Duplicate Recall@5 | Root-cause Recall@5 | Recommendation abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Memory validation | 95 | 0.696 | 1.000 | 1.000 | 0.897 | 0.853 |
| Memory test | 176 | 0.831 | 1.000 | 1.000 | 0.913 | 0.670 |
| PostgreSQL validation | 95 | 0.696 | 1.000 | 0.993 | 0.881 | 0.853 |
| PostgreSQL test | 176 | 0.831 | 1.000 | 0.967 | 0.901 | 0.670 |

All classifications required review. Both test runs withheld recommendations for all 20 authored unseen-cause cases. Every emitted step had an exact citation. An exact citation checks that the step matches the source text. Analysts still need to judge applicability and usefulness.

Recall@5 measures the fraction of eligible positives returned in the first five results. The test split has 38 queries with eligible duplicate positives and 136 with eligible root-cause positives. Queries without positives do not contribute to those recall averages. The same-code memory and PostgreSQL rows can be compared directly. Older values describe other code revisions.

## Reproduce the run

Use [the verification commands](DEPLOYMENT.md#verification-commands). Run validation before test for each storage backend. The script writes per-query results and the policy fingerprint to `eval/synthetic-v2/`. It rejects test scoring when the matching validation fingerprint is missing. Use a disposable database seeded with the current corpus for the PostgreSQL run. [Evaluation script](../backend/scripts/evaluate.py)

## Limits

The synthetic corpus shares authored incident patterns across splits. The evaluation excludes five restricted validation inputs and 24 restricted test inputs. Held-out ticket records stay out of the retrieval corpus. The evaluator provides only intake fields to the prediction path and uses labels and reviewer keys for scoring. The corpus and its earlier reports are documented in the [dataset report](dataset-v2-report.md) and [archived v1 evaluation](evaluation-report-v1.md).

This replay used no live provider or embeddings. It measures offline classification and lexical retrieval on authored incidents. Live provider quality, independently reviewed fixes, and real-world analyst time savings remain unmeasured.
