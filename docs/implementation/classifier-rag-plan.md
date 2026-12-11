Implement the classifier retraining and RAG improvement plan in:

/home/devyansh/Desktop/HCLTech

Use ECC, Superpowers, and Ponytail. Read the applicable AGENTS.md instructions and relevant skills. Use this course repository as supporting material:

/home/devyansh/Courses/ai-engineering-from-scratch

This request authorizes local implementation, dataset partitioning, training, and testing. Proceed beyond planning. Do not deploy, push, or change a running database.

First inspect the current Git status and existing implementation. Preserve unrelated work and existing uncommitted changes. The previous work was on codex/balanced-dataset-v2; verify the current branch.

Context
- The synthetic v2 dataset contains 1,300 tickets across 20 subcategories and six parent categories.
- Current partitions: 1,000 Historical, 100 Validation, 200 Test.
- Each subcategory and priority is balanced within the raw partitions; access-filtered cohorts are not necessarily balanced.
- Dataset, limitations, and evaluation are documented in:
  docs/dataset-v2-report.md
  docs/evaluation-report.md
  eval/synthetic-v2/
- The current classifier is a custom bag-of-words Naive Bayes model. Its synthetic test subcategory macro-F1 is approximately 0.942, but every prediction requires review.
- Training and inference prepare text differently.
- Validation/test timestamps overlap training history, and some incident families intentionally cross partitions.
- PostgreSQL retrieval uses full-text ranking plus optional vector search and reciprocal-rank fusion. A later lexical-overlap check can reject semantic matches.
- The seed process upserts records without removing stale v1 KB IDs.
- The dataset and KB approval metadata remain synthetic and have not received independent technical validation.

Implement in this order:

1. Audit and partition the data
Target 900 training, 200 validation, and 200 test tickets: respectively 45/10/10 per subcategory and 225/50/50 per priority.

Treat these as targets subject to incident grouping, temporal eligibility, and access constraints. Keep duplicate incidents and closely related authored variants together. Never duplicate rows, alter sensitivity flags, or fabricate timestamps to meet quotas.

Preserve the existing test as an exposed regression benchmark. Do not move its examples into training or claim reshuffling creates an unseen benchmark. Audit whether the proposed allocation is feasible and document any justified adjustment.

Maintain separate evaluation suites for independent-ticket classification and recurring-incident retrieval. Add a chronological evaluation that excludes future labels and evidence.

Create reproducible split manifests with IDs, hashes, grouping rules, seed, and exclusions. Keep outcome information and gold labels out of incoming-ticket features and retrieval evidence.

2. Train stronger classifier candidates
Compare the existing baseline with:
- TF-IDF plus logistic regression.
- TF-IDF plus a calibrated linear SVM.

Use consistent intake text preparation, word and character n-grams, and preserve negation and error codes. Fit all learned transformations within training folds.

Select the model through grouped cross-validation in training. Predict the 20 subcategories and derive parent categories from the taxonomy. Keep priority rules separate.

Audit metadata shortcuts and evaluate application-only performance.

3. Fix confidence and serving
Calibrate using held-out predictions within training, then select acceptance thresholds on validation without touching test results.

Separate category prediction, automatic acceptance, and resolution-evidence confidence. A known category can still lack a supported fix.

Report accepted-prediction precision, coverage, sample sizes, and uncertainty. Do not weaken reliability requirements simply to increase automation.

Persist preprocessing, model, taxonomy, calibration, and training metadata together. Load the frozen artifact for inference instead of fitting during requests.

4. Improve RAG
Use the existing infrastructure first.
- Create versioned corpus/index activation that excludes stale records.
- Apply access, time, approval, and known applicability constraints before candidate limits.
- Compare lexical, dense, and fused retrieval.
- Pin embedding model, dimensions, and corpus version.
- Tune candidate counts on validation.
- Replace unconditional lexical-overlap rejection with validated relevance handling while retaining diagnostic and applicability checks.
- Preserve complete short KB procedures and citations.
- Distinguish successful resolutions from failed attempts.
- Use category predictions initially as ranking hints.
- Add a reranker only if measured gains justify its latency.
- Request clarification when required diagnostic information is missing.

5. Evaluate and document
Measure classification macro-F1, per-class results, confidence reliability, automation precision/coverage, retrieval Recall@5 and MRR@5, recommendation applicability, citation support, abstention, and latency.

Include paraphrases, ambiguous tickets, misleading error codes, wrong-cause evidence, outdated KBs, failed fixes, missing details, and unsupported categories.

Compare baseline and candidate on identical corrected cohorts. Do not directly compare scores from different splits. Validate both in-memory and PostgreSQL behavior where available; report unavailable checks explicitly.

Use relevant course material on split auditing, TF-IDF, ML pipelines, hybrid retrieval, retrieval evaluation, and corpus freshness. Adapt the concepts to this project.

Work in verifiable increments, run appropriate tests, and keep progress updates concise. Finish with the actual split distribution, selected model, measured results, changed artifacts, reproduction instructions, rollback approach, and remaining limitations.

Complete all feasible local work. If genuine incoming-ticket data or human KB review is unavailable, document that limitation without claiming production readiness.