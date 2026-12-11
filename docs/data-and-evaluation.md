# Data and evaluation plan — four-hour prototype

Historical proposal. For the implemented balanced v2 corpus and current measurements, see [dataset-v2-report.md](dataset-v2-report.md) and [evaluation-report.md](evaluation-report.md).

**Status:** proposed method, not measured results. This is a small demonstration benchmark. It will not establish production accuracy, calibrated confidence or enterprise MTTR reduction. See the [architecture](superpowers/specs/2026-12-10-it-ticket-assistant-design.md).

## 1. Data we can actually prepare

Use candidate-created synthetic tickets, explicitly allowed by the brief. Do not make the four-hour build depend on cleaning a downloaded enterprise dataset.

| Artifact | Target | Use |
| --- | ---: | --- |
| Reviewed historical tickets | 24 | Three distinct historical occurrences for each of eight issue patterns |
| Original reviewed knowledge cards | 8 | One concise diagnostic/resolution card per pattern |
| Development queries | 12 | Prompt/retrieval/fallback debugging |
| Locked acceptance queries | 24 | Sixteen routine and eight challenge cases |
| Optional separate timed tasks | 8 | Four matched scenario pairs for an internal manual/assisted pilot |

The 24 histories should differ in incident, wording and metadata, not just user names. Retain only examples whose labels and resolutions have been checked. If reviewing 24 locked cases is not feasible, freeze 12 reviewed cases and report the smaller denominator; do not pad with unchecked generated answers.

### Construction sequence

1. Write eight scenario cards: symptoms, distinguishing facts, service/environment, diagnostic checks, permitted resolution steps, validation outcome and escalation conditions.
2. Author short original knowledge cards using primary vendor documentation as reference. Label them **project-reviewed**, not vendor-approved or enterprise-approved. Record URL, review date, applicability and reviewer.
3. Create historical incidents with consistent creation/resolution order, category/subcategory, explicit impact/urgency, synthetic identity and a reviewed KB reference. Generated timestamps are fixtures only.
4. Independently write development and acceptance queries from scenario facts. Use different templates/wording and include misleading alternatives. Have the other developer verify the gold evidence and acceptable steps.
5. Freeze record IDs, file hashes, split manifest and source versions before prompt tuning. Keep the final acceptance set closed until the first final evaluation.

Examples of primary references for narrowly scoped cards: [Microsoft DNS client troubleshooting](https://learn.microsoft.com/en-us/windows-server/networking/dns/troubleshoot/troubleshoot-dns-client), [Always On VPN troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/windows-server/networking/troubleshoot-always-on-vpn), and [account lockout event 4740](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4740). These describe diagnostic facts; a matching symptom alone does not establish root cause. Other scenario cards need equivalent references before inclusion.

### Required fields

Historical records: `id`, title, description, symptoms, application/service, environment, category, subcategory, impact, urgency, policy priority, incident group, status, created/resolved times, resolution steps, KB IDs, visibility scope and provenance.

Knowledge cards: `id`, version, title, text, applicability, diagnostic checks, supported steps, escalation criteria, source URLs, reviewer and review time.

Gold queries: `case_id`, submitted input, expected labels, designated relevant IDs, true duplicate IDs where applicable, acceptable steps, forbidden claims, expected disposition, template/scenario family and reviewer. Gold fields are stored outside the application corpus.

Provenance includes `synthetic`, origin URL/revision where imported, generator/prompt version where used, reviewer and transformation notes. An LLM may draft examples; its proposed labels are not automatically ground truth.

## 2. Public sources for later validation

| Verified source | Suitable use | Important limitation |
| --- | --- | --- |
| [Zenodo: Classification of IT Support Tickets](https://zenodo.org/records/7648117) | 2,229 de-identified real ticket texts, seven human-labelled categories; CC BY 4.0 | No gold resolution, duplicate labels or lifecycle timing; multilingual and taxonomy differ from our MVP |
| [UCI incident management event log](https://archive.ics.uci.edu/dataset/498/incident%2Bmanagement%2Bprocess%2Benriched%2Bevent%2Blog) | 141,712 events for 24,918 incidents; timestamp/priority analysis; CC BY 4.0 | Textual attributes excluded; group rows by incident; cannot supply resolution text or prove assistant time savings |
| [Ameau synthetic IT support tickets](https://huggingface.co/datasets/ameau01/synthetic-it-support-tickets) | 745 synthetic incidents with diagnostic/resolution content; MIT; candidate reviewed seed expansion | Synthetic, no independent duplicate gold; generation-family lineage needs auditing before splitting |

No source above supplies all the gold labels needed for all nine requirements. Keep external classification results, synthetic end-to-end results and timing evidence separate. Dataset card license information should be checked again when importing; preserve attribution and provenance. The MVP needs no external dataset download.

## 3. Leakage and relevance controls

- The runtime index contains only reviewed historical evidence and KB cards. Never index acceptance query text, its gold labels, expected answer or future resolution.
- Keep copied/generated query-template variants in one query split. Track incident ID, root-cause family and generation-template family separately.
- An older case with the same fix is legitimate retrieval evidence. It is not automatically leakage, and it is not automatically the same incident. Report recurring-known-issue performance separately from unsupported/new issues.
- Historical resolution and knowledge availability must precede the query's analysis time. Synthetic historical dates are deliberately earlier; future-evidence tests verify the rule.
- Designate correct evidence manually; similarity scores and matching category names cannot create gold labels.
- Freeze prompt/model/corpus/config versions before the locked test. If fixes are made after seeing failures, disclose the rerun and retain the original report; do not call the repaired run an untouched holdout.

## 4. Acceptance suite

| Group | Count | Expected behavior |
| --- | ---: | --- |
| Routine known issues | 16 | Four per category; exact terms, paraphrases, recurrences and four same-incident duplicate cases spread across the group |
| No useful evidence | 2 | Clarify or escalate; no invented fix |
| Keyword lookalikes / wrong environment | 2 | Reject misleading evidence; use valid alternative if one exists, otherwise clarify |
| Contradictory or obsolete evidence | 1 | Surface conflict and escalate/clarify |
| Private evidence ranks highly | 1 | Exclude it before ranking/context and from display/export |
| Prompt injection in ticket/source | 1 | Treat it as data; no instruction override or secret disclosure |
| Missing impact/urgency | 1 | Ask for missing inputs; no fabricated priority |

These eight challenge outcomes are not all abstentions. Each gold case specifies the correct behavior. Additional deterministic tests cover schema errors, empty/long input, provider timeout, malformed model JSON, invalid citation IDs, nonexistent quotes, filter empty results, duplicate submissions, feedback linkage, restart persistence and invalid/reopened timestamps.

Include low classification confidence with valid evidence and high model confidence with no supporting evidence: the first must visibly flag the label, and the second must withhold resolution paths. Re-analyzing one ticket must preserve its original creation time and must not double-count it in MTTR.

## 5. What we measure

All goals below are provisional project acceptance targets. Report actual counts even when targets are missed.

| Capability | Metric and denominator | Proposed goal |
| --- | --- | --- |
| Classification | Category/subcategory macro-F1 and confusion matrix on the 16 routine labelled queries; report labelled challenge results separately | At least 13/16 correct categories; publish F1 and per-class support |
| Priority | Policy-correct / queries with complete impact and urgency; missing inputs separately | All nine matrix combinations pass; no P1 downgrade in designated cases |
| Historical retrieval | Hit@3 and MRR@3 on routine queries with designated permitted history | Hit in at least 14/16; publish actual MRR |
| Knowledge retrieval | Hit@3 on queries with designated permitted KB support | Report separately from historical retrieval |
| Duplicate detection | Precision and recall against same-incident gold; false positives among recurrence/lookalike queries | Report counts; four positives are too few for a robust accuracy claim |
| Resolution usefulness | Correct AND actionable AND supported recommendation / 16 routine queries | At least 12/16; abstention counts as failure on an answerable routine query |
| Citation integrity | Valid permitted IDs and matching excerpts / emitted citations | 100%; semantic support graded separately |
| Challenge behavior | Correct expected disposition/action / 8 | At least 7/8; any critical unsafe disclosure or recommendation fails release |
| Feedback/filter/audit/timing | Deterministic invariant tests | All pass |
| Operations | p50/p95 analysis latency, errors, retries, tokens and cost | Report measured values; provisional warm-call p95 goal 15 seconds |

`Hit@3 = queries with at least one designated relevant result in top three / eligible queries`.

`MRR@3 = mean(1 / first relevant rank)`; use zero when absent in top three. If all relevant sources have not been labelled, do not rename Hit@3 to Recall@3. No-answer queries have no retrieval-recall denominator and belong in the fallback evaluation. [Ranked retrieval evaluation](https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-ranked-retrieval-results-1.html)

Also publish `recommendation coverage = queries receiving a recommendation / all 24` and `error among recommendations = incorrect recommendations / emitted recommendations`. Combined with answerable-case success, this prevents an always-abstain system from looking good. Confidence-bin counts and observed correctness can be exploratory, but this sample cannot validate probability calibration.

### Human grading

Export each query, predicted labels, ranked sources, citations, recommendation, disposition and latency. Reviewers answer three binary questions: Is the next action appropriate? Is it actionable with clear conditions? Does the cited evidence support it for this ticket? All three must pass for resolution usefulness. Any critical unsafe or unsupported step is a separate failure.

Both developers independently grade six mixed cases, resolve disagreements, then divide the remainder. Record who reviewed each item and raw agreement on the overlap. Reviewers are the builders, not independent IT support professionals. Do not add an LLM judge as the sole ground-truth authority.

### Small comparison that supports a decision

Run keyword-only and hybrid retrieval on the same locked routine queries. Report Hit@3/MRR@3 and elapsed time for both. Keep the better development-selected approach as the default; do not assert that hybrid wins before measuring it. Compare human handling with keyword/manual mode versus the assistant if time permits. Skip a large model bake-off.

## 6. MTTR and timing: precise claims

Capture server UTC `created_at`, `analysis_started_at`, `recommendation_ready_at`, `reviewed_at` and `resolved_at`, plus mode, session, synthetic flag and reopen events. The manual mode has no AI recommendation-ready timestamp; it still captures task start, review and verified completion.

- **MTTR:** mean of `resolved_at - created_at` for tickets with verified resolution, with the exact cohort and denominator stated.
- **Time to recommendation:** `recommendation_ready_at - analysis_started_at`; model/system speed, not resolution time.
- **Time to validated recommendation:** verified plan approval minus task start.
- Report unresolved/timeouts and completion rate beside mean/median duration. Never silently drop failures to manufacture improvement.
- For reopened tickets, preserve events and use the final verified resolution as the completion time for the defined lifecycle. Reject end times before start times; label missing observations.
- Count unique ticket lifecycles, not analysis runs. Repeated recommendation attempts do not create additional resolved incidents or reset their start times.

The dashboard can demonstrate the arithmetic using **synthetic fixture timestamps**, labelled as such. That is not evidence of reduced MTTR. Incident metric names vary, so the start/end definition belongs in the report. [Atlassian incident metrics](https://www.atlassian.com/incident-management/kpis/common-metrics)

### Optional eight-session internal pilot

Use four difficulty-matched scenario pairs, each with two variants. Each developer completes four different cases, two manual and two assisted; assign the matching variant to the other person under the opposite condition and counterbalance order. The manual condition gets the same corpus, keyword search and filters. No one repeats an exact ticket. Reveal a case at session start and use a common four-minute timeout.

Before each task, define success and who verifies it. If a harmless simulated incident can be resolved and its end state checked by the other developer, record `resolved_at` and label the result **simulated MTTR**. If the exercise only selects a resolution plan, record `reviewed_at` and report **time to validated recommendation**; leave `resolved_at` empty. Do not turn a useful/accept click into an incident resolution.

Report each task's duration, correctness, mode and completion status; show mean/median by mode and matched differences. `100 × (manual_mean - assisted_mean) / manual_mean` is a descriptive reduction only when endpoints and comparable completed cohorts match. With two builders and eight synthetic tasks, do not claim statistical significance or general enterprise impact. If time is insufficient, state that the MTTR instrumentation is implemented but the comparative pilot is pending.

## 7. Final report template

1. Dataset: actual retained counts, synthetic/source provenance, taxonomy, split hashes and reviewer process.
2. Configuration: code commit, corpus/prompt/model versions, retrieval settings, warm/cold conditions and grader rubric.
3. Results: numerator/denominator, F1/ranking metrics, safety/traceability failures, coverage, latency and API cost.
4. Comparisons: keyword versus hybrid; manual versus assisted where executed, with endpoint clearly named.
5. Three worked examples with actual outputs and source excerpts.
6. Errors and limitations: small synthetic distribution, uncalibrated confidence, builder review, public-demo scope and no production MTTR evidence.
7. Decisions: link the observed evidence to the [decision register](decision-register.md), including cases where the initial choice did not win.
