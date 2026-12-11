IT TICKET ASSISTANT | BALANCED SYNTHETIC DATASET v2

All tickets, labels, outcomes, timestamps and KB approval states are simulated.
The language was agent-authored, not independently human- or vendor-reviewed.
This is a development benchmark, not an untouched test or a production sample.

BALANCE
1,300 master tickets: 1,000 Historical, 100 Validation, 200 Test.
Each of 20 subcategories has exactly 50 Historical, 5 Validation and 10 Test rows.
Each priority has exactly 250 Historical, 25 Validation and 50 Test rows.
Parent category totals differ because they contain different numbers of subcategories.
All nine High/Medium/Low impact/urgency pairs occur in each split. Pair frequencies
are intentionally unequal so that the existing policy and equal priority counts agree.

APPLICATIONS AND KNOWLEDGE
Four fictional suites host multiple components: Corporate Workspace, Finance
Workspace, Engineering Workspace and Operations Workspace. The application field
identifies the affected suite, not the responsible component or target category.
The application_version field identifies the affected component's version.
Payroll/Expenses exist in Corporate/Finance; Build queue/Issue tracking exist in
Corporate/Engineering/Operations; ERP reporting exists in Corporate/Finance/Operations.
The other components serve all four suites. These are authored demo deployments.
178 KB applicability records are copies of 48 original articles, NOT 178 independent
solutions. Preserve source_reference, approval_status, versions and sensitivity.
Approval remains simulated; review_status explicitly records the lack of human review.

LOADING AND LEAKAGE
Only Historical AND Resolved tickets belong in the runtime history index.
Exclude evidence resolved after the incoming ticket's creation and filter restricted
records before ranking or display. Normal/Restricted are simulated access tiers.
Use validation_inputs.csv and test_inputs.csv for prediction. Master labels,
evaluation_key.csv and provenance.json are reviewer-only and must never be features.
Only Approved, non-superseded, compatible KB articles may support a suggested path.
Resolved status alone is not success: failed attempts and workarounds remain present.
Match duplicate_group_id for strict duplicates; root_cause_id for broader relevance.
Sharing a root cause alone does not establish a duplicate incident.

SPLITS AND COVERAGE
Split-specific banks contain distinct titles and symptom phrases; descriptions use
separate sentence frames. Underlying known scenarios and diagnostic facts intentionally
overlap. Exact-string separation does NOT establish semantic independence.
20 test cases, one per subcategory, have test-only causes without KB answers. Their
category remains familiar. They test missing resolution evidence, not unseen categories.
Known-incident follow-ups retain historical incident identity and are a separate slice.
The original four test-only causes were replaced as part of these 20 authored cases.
provenance.json records the authoring family and synthetic review status for every ID.
manifest.json records original archive, authoring, generator and output file hashes.

EVALUATION
Balanced counts refer to the complete files. Normal-access scoring excludes Restricted
rows, so its class counts are not necessarily equal. Report both counts and exclusions.
Fit confidence on Validation only and freeze policy before Test scoring. Test is an
authored development/regression benchmark; do not claim independent final accuracy.
Priority is policy-derived; include its rules baseline. Citation checks do not prove
technical correctness or usefulness. A real analyst must review proposed resolutions.
Generated manual/AI labels and timings only test arithmetic, never real time savings.
audit_log.csv and feedback.csv are empty seed schemas; collect observed runs separately.
No actual feedback, approval, completed resolution or MTTR improvement is fabricated.

REPRODUCE
From repository root:
  python -m backend.scripts.build_dataset_v2 --publish
  python -m backend.scripts.calibrate_classifier
  python -m backend.scripts.evaluate --split validation
  python -m backend.scripts.evaluate --split test
Current evaluations go to eval/synthetic-v2; eval/hosted contains historical v1 runs.
The generator refuses to overwrite nonempty audit/feedback CSVs. It changes local files,
not a running database. Restart the demo backend to reload local sources.
The untouched v1 input files are preserved in data/archive/synthetic-v1.zip.
