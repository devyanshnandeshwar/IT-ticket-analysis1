# Assisted intake, classification, and priority

When an analyst runs assisted analysis, the API validates the current ticket before retrieving evidence. Manual search follows a separate route. The [intake code](../backend/ticket_api/classification.py) and [analyzer](../backend/ticket_api/analysis.py) implement this policy.

## Scope and labels

Relay screens empty or unsuitable requests before calling the provider. For other requests, the provider returns structured scope, category, subcategory, and cited ticket facts. The server validates the category pair against the supported taxonomy and checks that cited text appears in the ticket. A category hint helps interpret the request and cannot authorize retrieval.

| Intake result | What the analyst sees |
| --- | --- |
| Supported | A suggested classification and retrieval for applicable history and articles |
| Needs information | A request for the missing symptom or context |
| Hardware review or outside scope | An analyst handoff |
| Invalid request | No automated evidence search |
| Provider unavailable or budget exhausted | Pending analyst review |

Provider confidence is an uncalibrated self-report. Analyst decisions are recorded separately from the original prediction. Changing a classification leaves the earlier analysis and ticket resolution state intact.

## Priority and diagnostics

Priority uses the following impact and urgency matrix.

| Impact | High urgency | Medium urgency | Low urgency |
| --- | --- | --- | --- |
| High | P1 | P2 | P3 |
| Medium | P2 | P3 | P4 |
| Low | P3 | P4 | P4 |

Explicit impact and urgency take precedence when supplied. Inferred values need supporting evidence. Missing values can leave priority unset and prompt the analyst for context. The optional diagnostic call checks article-specific clues against numbered ticket facts. A diagnostic result cannot change the intake category or priority. [Priority rules](../backend/ticket_api/priority.py) · [Diagnostic checks](../backend/ticket_api/diagnostics.py)

## Model configuration and budget

Enable provider intake with an API key, an account-supported structured-output model, and a positive `CLASSIFICATION_DAILY_TOKEN_BUDGET`. Set `OPENAI_BASE_URL` for a compatible provider. The deployment guide lists the separate flags for embeddings and optional model-assisted step selection. [Deployment guide](DEPLOYMENT.md#configure-provider-intake)

The API reserves tokens before intake and diagnostic requests against a shared UTC-day budget. When the provider reports usage, the API reconciles the reservation against that count. Failed requests can retain reserved tokens. The workspace receives usage and the next reset time from `GET /api/v1/budget?stream=true`. Provider-side rate limits and optional embedding or resolution usage are separate from this budget.

## Offline evaluation

The frozen Naive Bayes model and experimental TF-IDF candidates belong to the offline benchmark. The model bundle records its taxonomy, text features, and training provenance. Group and time constraints prevent promotion of the experimental candidates on this dataset. The current reports describe offline predictions and lexical retrieval. They do not measure the hosted Groq workflow. [Evaluation](evaluation-report.md) · [Classifier experiments](classifier-rag-implementation.md)
