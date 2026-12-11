# Non-synthetic dataset review

Reviewed 2026-12-11 using the Ponytail workflow: inspect the original brief, verify provenance, inspect actual files, and recommend only what the evidence supports. No application data or models were replaced.

## Decision

No inspected Kaggle dataset is a complete replacement for Relay's synthetic end-to-end corpus. The strongest text-rich Kaggle candidate is [Helpdesk Tickets — High Quality GitHub Issue](https://www.kaggle.com/datasets/tobiasbueck/helpdesk-github-tickets), version 6. Use a reviewed subset for software-support retrieval and evidence evaluation. It contains real source-linked issues selected using AI; selection is distinct from generating the ticket content. It is not representative of a general enterprise service desk.

For real enterprise lifecycle data, use [Incident Management Event Log (UCI), Breno Silva Barros Rangel's Kaggle mirror](https://www.kaggle.com/datasets/brenosilvabarros/incident-management-event-log-uci), version 1. Its counts match the original UCI documentation. It has no natural-language ticket descriptions or resolution instructions.

For a directly relevant, provenance-backed classification benchmark, [Classification of IT Support Tickets on Zenodo](https://zenodo.org/records/7648117) is preferable to Kaggle uploads with undocumented origins. It contains 2,229 real tickets labelled into seven categories by three IT professionals. This is an explicitly non-Kaggle alternative; its files were not downloaded in this review.

## What the brief requires

The original `ITTicketAnalysis&Resolution_AIEngineer_Usecase1.docx` requires classification (FR-01), ranked historical retrieval (FR-02), evidence-backed resolution paths and citations (FR-03/04), fallback (FR-05), feedback (FR-06), filters (FR-07), audit output (FR-08), and assistant-versus-manual MTTR measurement (FR-09). Synthetic data is permitted, but the user's new requirement is non-synthetic evidence.

The current supplied CSV has 1,300 tickets: 1,000 historical, 100 validation, and 200 test. Its README explicitly declares simulated labels, outcomes, timestamps, and templated language. It supports system demonstrations, not independent production-accuracy or MTTR-improvement claims.

## Actual file checks

Counts below were measured by parsing the downloaded Kaggle CSVs with Python's standard CSV library, rather than copying their cards.

| Candidate | Measured contents | Valid use | Main limitation |
| --- | --- | --- | --- |
| GitHub tickets v6 | 15,955 rows, 15,955 unique IDs and source URLs, 986 repositories | Real issue text, source citations, comment retrieval, repository/date filtering | Software-development domain; no unified enterprise taxonomy, verified fix labels, or manual/assisted baseline |
| UCI Kaggle mirror v1 | 141,712 events, 24,918 distinct incident IDs, 36 columns | Incident lifecycle analysis, structured priority and filtering checks | No textual descriptions or resolution steps; events are not independent tickets |
| [Vipul Shinde's Incident Response Log](https://www.kaggle.com/datasets/vipulshinde/incident-response-log) v2 | 119,998 events, 20,769 distinct incident IDs | A smaller lifecycle corpus if explicitly documented | Card advertises the full 141,712-event source; downloaded contents do not match that claim |

### GitHub checks and caveats

- Use `github_issues_tickets.csv` or the structured JSON. The overview CSV has fewer comments and an apparent label-position problem: `label_2` is empty on 15,951 rows, while later label columns contain values.
- Title, body, source URL, creation time, closure time, and first comment are populated on every row. Two rows are extra exact title/body duplicates; IDs and URLs are unique.
- All issues are closed: 14,997 have `state_reason=completed`; 958 have `not_planned`. Closure is not proof of a successful resolution. Even `completed` requires checking the discussion.
- No closure timestamp precedes creation. Creation dates span 2010-12-05 through 2024-08-17.
- 4,004 issues contain at least one captured comment posted after closure. Enforce evidence availability at the query time; do not feed future replies into intake classification.
- The CSV exposes ten comment slots. Do not assume every issue has its complete discussion.
- Three source spot checks matched issue title, issue text/date or state information: [Angular #50166](https://github.com/angular/angular/issues/50166), [simdjson #769](https://github.com/simdjson/simdjson/issues/769), and [VSCodium #1782](https://github.com/VSCodium/vscodium/issues/1782). This supports provenance but is not an exhaustive authenticity audit.
- The Kaggle card states that GPT-4o-mini participates in selecting issues. This creates selection bias; it does not by itself make the source text synthetic. Public handles and discussion content are present, so this is not an anonymized enterprise corpus.
- The posted Kaggle license is CC BY-NC-SA 4.0. Record that restriction before deciding whether the intended organizational use is suitable; no permission beyond the posted terms was established here.

### UCI checks and caveats

The [original UCI source](https://archive.ics.uci.edu/dataset/498/incident+management+process+enriched+event+log) documents an anonymized ServiceNow audit export from an IT company. Its fields include impact, urgency, priority, assignment, reopen count, creation/update/resolution/closure times, and problem references. Textual information was excluded; values such as `Category 55` and `Symptom 72` are coded categories, not diagnostic descriptions. A `knowledge` boolean is not KB article content.

In the full Kaggle mirror, 3,141 event rows have missing `resolved_at`; 139,417 have missing `problem_id`. These are event-row counts, not distinct incident counts. A shared problem ID is not automatically a duplicate-ticket gold label. Split and aggregate by incident ID, retain reopen handling, and prevent future lifecycle attributes from entering an intake prediction. Preserve missing values (`?`) as unknown.

The original UCI page posts CC BY 4.0; the full Kaggle mirror posts CC BY-SA 4.0, while Vipul's mirror posts CC0. The cards are inconsistent. Prefer the original source and attribution when importing rather than assuming a mirror's permissive label overrides upstream terms. The full mirror's counts/schema were checked, but byte-for-byte equality to the UCI download was not checked.

## Candidates not accepted as verified non-synthetic

- [Adison Goh: IT Service Ticket Classification](https://www.kaggle.com/datasets/adisongoh/it-service-ticket-classification-dataset): card reports 47,837 rows, eight categories, and only `Document`/`Topic_group`. No original organization, collection method, or annotation provenance was supplied. Potential classification candidate, but real-world origin remains unverified; not a resolution corpus.
- [Parth Patil: IT Support Ticket Data](https://www.kaggle.com/datasets/parthpatil256/it-support-ticket-data): claims real-world data but lacks a traceable collection source in the inspected card. Not accepted on that claim alone.
- [Tobias Bueck: Multilingual Customer Support Tickets](https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets): current Kaggle metadata explicitly tags it synthetic. This is a different dataset from the GitHub issue collection above.
- [Suraj: Customer Support Ticket Dataset](https://www.kaggle.com/datasets/suraj520/customer-support-ticket-dataset): inspected card lacks sufficient collection provenance to establish non-synthetic origin. Not certified as real, and not declared definitively synthetic from this evidence alone.
- [Ahsan: IT Support Tickets](https://www.kaggle.com/datasets/ahsanneural/synthetic-it-support-tickets): explicitly synthetic.

## Smallest useful adoption

1. Keep the existing synthetic fixtures for deterministic application checks and report their results separately.
2. Build a small human-reviewed real GitHub issue subset for retrieval and citation evaluation. Retain source URLs, repository/version applicability, chronological evidence, and explicitly reviewed resolution excerpts. Do not automatically turn every comment into a resolution.
3. Group exact/near duplicates and related issue families before splitting. Hold out repositories or use chronological splits to test transfer. Label relevant historical matches manually; source similarity is not duplicate ground truth.
4. Use the real Zenodo benchmark for category evaluation under its original taxonomy; map only defensible categories to Relay. Do not invent priority or subcategory gold labels.
5. Use UCI separately for lifecycle arithmetic. These unrelated datasets cannot be joined into real end-to-end incidents. Historical closure times cannot establish assistant-caused MTTR reduction; run a prospective manual-versus-assisted study, or report time to a validated recommendation if no actual incident is resolved.

## Reproducibility

Downloaded archives are in `/tmp/hcl-dataset-review/`: `github.zip`, `uci.zip`, and `incident.zip`. Temporary files may be removed by the host. SHA-256 values below refer to uncompressed CSV bytes:

| File | SHA-256 |
| --- | --- |
| GitHub `github_issues_tickets.csv` | `b089d89c59f417152feef245b6a577c10c13714d3fe83836a4c9c0942579ad55` |
| Full UCI mirror `incident_event_log.csv` | `fd184bbfd62329cfe093e99da2ea7071905f2ead91900b448eb2635870821bef` |
| Vipul mirror `incident_event_log.csv` | `5d77ea4853e443cf8447fca0f3089b7689e5469225cb68f72b2b9feea5f2d0d2` |

Not performed: model training, corpus replacement, exhaustive source/PII verification, complete resolution annotation, or a real MTTR experiment. The recommended datasets improve specific evaluation dimensions; none alone validates all nine requirements.
