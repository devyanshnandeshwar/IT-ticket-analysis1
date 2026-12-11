# SDD ledger — plan: docs/implementation/classifier-rag-plan.md

Branch: codex/balanced-dataset-v2. Existing dirty work preserved; initial binary diff and hashes saved under /tmp/hcltech-before-retraining*.

Goal: reproducible, leakage-audited classifier experiments and safer retrieval using the existing synthetic dataset.
Action owner: support analyst; category prediction never establishes a supported resolution.
Success: identical-cohort macro-F1, reliability/coverage with Wilson intervals, Recall@5/MRR@5, citation/applicability checks, latency.
Guardrails: no restricted/future evidence, no gold/outcome features, no deployment/push/running database mutations. Acceptance requires Wilson lower bound >= .90 and >=20 validation examples (existing policy requirement).
Rollback: unset CLASSIFIER_ARTIFACT, retain prior model bundles/corpus snapshots; reverse only this implementation's diff, never reset existing dirty work.

Pre-flight: split manifests feed training and evaluation; frozen bundles feed inference; corpus version/eligibility predicates must match memory and PostgreSQL; old evaluation outputs remain untouched.
Ruling: preserve current branch and dirty workspace instead of creating a clean worktree — the plan explicitly requires extending these uncommitted dataset changes — the patch must be reviewed alongside existing work.
Ruling: exact 900/200/200 allocation is infeasible under connected incident/authored-phrase grouping. Preserve original test as exposed regression; report strict infeasibility, evaluate independent subsets separately, and do not promote a candidate from invalid CV — stronger claims require new independently authored data.
Ruling: use original 1000/100/200 partitions for experimental recurring-incident comparisons, with access/time-filtered cohorts and independent subsets explicitly named; do not rewrite source CSV partitions — these scores cannot support an unseen-benchmark claim.

Task 1: in progress — deterministic grouping, split manifests, time/access/feature audit.
Task 1: complete — audit manifest emitted; grouping/determinism/access tests pass. Original source partitions remain 1000/100/200; training access cohort 912. Strict grouped selection infeasible.
Task 2: complete with data constraint — TF-IDF word/character LR and linear SVM shadow models trained; nested grouped selection and calibration refuse this data. No model selected; frozen baseline retained. Five initial retraining tests RED→GREEN.
Task 3: in progress — safe JSON baseline plus trusted checksummed candidate bundles; no request-time fitting; category acceptance independent of resolution evidence.
Task 4: in progress — memory/SQL eligibility before limits, guarded semantic recommendations, failed-fix rejection, versioned transactional corpus activation. Database migration/seed not executed.
Task 3: complete — default safe JSON baseline trained from the same title/description intake contract, artifact/taxonomy/time checks, no request-time fit; experimental candidates remain checksummed trusted-local joblib bundles. Acceptance/evidence state separate. Frozen/temporal/checksum tests passed.
Task 4: complete locally — BM25 memory ranker, pinned optional dense/RRF branches, version/approval/access/time filters, transactional versioned corpus activation migration prepared. Semantic diagnostics and failed-attempt regression tests RED→GREEN. No running database changed.
Task 5: in progress — same-cohort classifier/retrieval reports, metadata-wording ablation, eight synthetic challenges, final suite/review/report.
Ruling: PostgreSQL execution, dense/fused quality evaluation, and reranking measurements are unavailable locally without a disposable pgvector database and pinned embedding corpus; implement contracts/tests and report unavailable checks explicitly — SQL/vector quality remains unverified here.
Final review: one fresh read-only reviewer completed; no additional reviewers dispatched.
Final: fixed uncertain/negated semantic diagnostics — four diagnostic-denial/question regressions RED→GREEN; missing confirmation now emits the source-specific question.
Final: fixed classifier/active-corpus binding — corpus activation mismatch regression RED→GREEN; no category acceptance from a mismatched artifact.
Final: fixed unmeasured fused configuration inheriting lexical tuning — retrieval-mode regression RED→GREEN; saved lexical mode honored and tuning scoped by corpus/mode.
Final verification: 63 sandbox-safe tests passed after review fixes; 22 focused retraining/RAG checks passed. Earlier full suite: 68 passed/8 PostgreSQL skipped; TypeScript checking passed. Final full-suite rerun was not executed: automatic approval review failed because workspace credits were exhausted. No running database was contacted.
Final verification: deterministic audit bytes reproduce the split manifest; frozen baseline code hashes match current sources; compileall and git diff --check passed.
Final: minor (deferred): split quota feasibility is a dataset-specific necessary-condition audit, not a general constrained allocation solver.
Final: minor (deferred): failed-action detection recognizes the authored sentence template, not arbitrary natural-language descriptions; scope documented in code/report.
Final: Ruling: PostgreSQL execution, dense/fused quality and reranker benefit remain unmeasured — no disposable pgvector database or pinned embedding corpus was used — those behaviors require validation before deployment.
Final: Ruling: independent KB correctness and production readiness remain unjudged — genuine incoming tickets and human technical review are unavailable — synthetic support metrics cannot establish production reliability.
Final: Ruling: leave the existing branch/workspace uncommitted with all local changes preserved — user prohibited pushing/deployment and did not request integration — review remains local and includes prior dirty work.
Task 5: complete for feasible local scope — docs/classifier-rag-implementation.md, classification/retrieval reports, challenge results and reproduction/rollback instructions written. Final full-suite rerun still needs approval-system credit recovery; model promotion/data coverage and unavailable checks remain explicitly blocked.

Publication follow-up: user explicitly authorized bringing all accumulated changes to their confirmed fork devyanshnandeshwar/IT-ticket-analysis1. Prepared branch codex/balanced-dataset-v2 on fork main 8d38da2, preserving fork deployment configuration. Complete backend suite now passed: 74 passed/8 PostgreSQL skipped, including workflow tests and all review regressions. This supersedes the earlier approval-credit blocker. Main/deployments/databases remain untouched.
