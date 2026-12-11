# Balanced dataset v2 — improvement report

Completed locally on 2026-12-11 using ECC's MLE data-contract guidance, Superpowers planning/TDD/verification and independent review, and Ponytail's minimal-change approach. All data remains explicitly synthetic and agent-authored. No independent human or vendor verification is claimed.

## Balance retained

| Split | Total | Per subcategory (20) | Per priority (P1–P4) |
| --- | ---: | ---: | ---: |
| Historical | 1,000 | 50 | 250 |
| Validation | 100 | 5 | 25 |
| Test | 200 | 10 | 50 |

Parent categories are not equal: Network, Identity, Collaboration and Endpoint each have 195 total rows; Business Apps and Platform each have 260 because they contain four rather than three subcategories. Normal-access evaluation excludes Restricted rows, so that filtered cohort is not perfectly balanced. All nine impact/urgency pairs occur in each split; equal priority totals require unequal pair frequencies under the existing matrix.

## Measured structural changes

| Check | v1 | v2 |
| --- | ---: | ---: |
| Application-only validation accuracy | 100% | 15% |
| Application-only test accuracy | 100% | 8.5% |
| Test titles occurring exactly in history | 197/200 | 0/200 |
| Test descriptions occurring exactly in history | 0/200 | 0/200 |
| Test symptoms occurring exactly in history | 200/200 | 0/200 |
| Distinct historical symptom strings | 40 | 100 |
| Distinct test symptom strings | 40 | 100 |
| Distinct historical descriptions | 933 | 1,000 |
| Impact/urgency pairs represented per split | 4/9 | 9/9 |
| Test-only cause queries | 4 in four subcategories | 20, one per subcategory |

The application baseline learns the most common subcategory per application from Historical and scores the held-out split without reading text. See [machine-readable measurements](../eval/synthetic-v2/data-quality.json).

## What changed

- Four fictional modular workspaces replace one-application-per-subcategory assignments. A workspace can have network, identity, endpoint or component faults; component versions remain explicit. Payroll/expense and engineering modules have restricted, documented applicability.
- Two authored banks supply 260 title/symptom pairs, partitioned by Historical/Validation/Test. Descriptions combine those with separate split-specific frames and available diagnostic observations. This increases variation but remains templated.
- Known duplicate/incident identities, environments and historical timing are retained. Existing 103 unsuccessful historical attempts, temporary workarounds, restricted sources and draft/deprecated articles remain challenge fixtures. Concrete previously attempted actions are preserved in all 38 failed-attempt query cases.
- Twenty new test-only causes have no historical or KB answers. Their original ticket IDs and category/priority counts remain stable; their outcome fields are unknown and status is Open. All are Normal visibility so the default evaluation includes them. Five formerly Restricted rows therefore become Normal, changing the test evaluation cohort from 171 to 176. All sensitivity flags are simulated fixture metadata, not real access permissions.
- KB applicability expands 48 original cards into 178 records: 130 Approved, 32 Deprecated and 16 Draft. These are not 178 independent resolutions. Original references, simulated review status, diagnostic requirements, versions and supersession links are preserved.
- CSVs, runtime sources, UI catalog and validation confidence policy are synchronized. Historical runtime source versions now say `synthetic-v2`. Per-ticket authoring lineage stays outside the runtime evidence schema. Manifests record file, archive, generator and authoring hashes.

## Reproduction and rollback

From the repository root, using the existing Python environment:

```bash
.venv/bin/python -m backend.scripts.build_dataset_v2 --publish
.venv/bin/python -m backend.scripts.calibrate_classifier
.venv/bin/python -m pytest backend/tests/test_dataset_quality.py -q
.venv/bin/python -m backend.scripts.evaluate --split validation
.venv/bin/python -m backend.scripts.evaluate --split test
```

The generator is deterministic, needs no network or new packages, and refuses to overwrite nonempty audit/feedback seed files. `--output /tmp/review-v2` builds a separate raw copy; omit `--publish` to leave the application artifacts untouched. The original source snapshot is [synthetic-v1.zip](../data/archive/synthetic-v1.zip). Older evaluation reports are preserved, not relabelled as v2.

No running database was changed. Restart the demo backend for local changes. For PostgreSQL evaluation, use a fresh disposable migrated database: the existing seed script upserts and does not remove old v1 KB IDs, so seeding over a v1 database can leave mixed evidence. Database migration/replacement is outside this change.

## Remaining limits

Verification completed: 10 dataset-quality tests; 52 backend tests passed with 7 PostgreSQL tests skipped because no test database was configured; TypeScript checking and production frontend build passed; all 3 browser workflows passed using installed Chrome. Independent review verified the attempted-action regression fix and found no further material issue. Local edits are on `codex/balanced-dataset-v2`; no changes were committed, pushed or deployed.

Exact-string separation is not semantic independence. The same authored known scenarios and diagnostic clues remain across splits. Test labels, causes, approval states, timing and outcomes are simulated. KB content still needs technical review; no authoritative vendor citations have been invented. Error-code patterns and fixed synthetic wording remain possible shortcuts. Missing impact/urgency behavior is covered in API tests, not in the balanced priority-labelled CSV benchmark. There are still only 20 unseen-cause cases, and they are familiar categories rather than out-of-taxonomy tickets.

The current classifier flags all predictions for review because no validation threshold meets its reliability target. Current evaluation measures model and retrieval behavior, not the correctness or usefulness of every suggested action. Actual feedback and a manual-versus-assisted study are still needed. See [evaluation-report.md](evaluation-report.md).
