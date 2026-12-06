# Token-cost workpad (planning notes, not `DESIGN.md`)

The course requires the submitted `DESIGN.md` to be written by students without
AI. These are measurements and questions for Ruochen to verify, then describe in
her own words. No observed run or dollar total exists yet.

## What one renter task can bill

| Stage | Count in one task | Measurement needed |
| --- | --- | --- |
| Lease extraction | Every actual model request, including retries | Model ID; billed input and output tokens for each request. Andrew owns this adapter. |
| Investigator | One request per tool-loop iteration; Wenyu's current loop allows at most five initial/continuation requests | Model ID and input/output usage for *each* request, including a failed or blocked final response. |
| Critic | One model request when enabled | Critic model ID and input/output usage. |
| Revision | Zero or one more Investigator request when Critic returns `revise` | Record separately; the review itself is already counted above. |
| Embeddings | Each document/policy indexing request and each retrieval-query request made during the task | Embedding model ID and billed input tokens. Mark policy-index embeddings created before the task as setup cost rather than silently charging them to every task. |

PDF parsing, HPD snapshot reads, `Decimal` arithmetic, and deterministic guardrails
make no model-token calls by themselves. Cloud Run compute charges are a different
cost category and should not be folded into a token-only estimate.

## Calculation

For each generation call `i`, use its own model's published dollars-per-million-token
rates and **actual billed** input/output usage:

`C_generation = sum_i[(input_i * input_rate_i + output_i * output_rate_i) / 1,000,000]`

For each embedding call `j`:

`C_embedding = sum_j[embedding_input_j * embedding_rate_j / 1,000,000]`

`C_task = C_generation + C_embedding` for calls attributable to that task. If the
provider bills cached input, batches, or other token classes differently, record
those classes separately instead of applying the standard input rate. Note the
pricing source/date, currency, and whether rates are direct API or Vertex AI.

## Record one real run after integration

| Field | Value to fill from the same run |
| --- | --- |
| Run ID and UTC timestamp | TBD |
| Preset or anonymized input | TBD |
| Critic enabled? Revision triggered? | TBD |
| Generation calls: stage, model ID, input tokens, output tokens | TBD |
| Embedding calls: stage, model ID, billed tokens; task versus setup | TBD |
| Published prices, provider, pricing date and URL | TBD |
| Per-stage and total USD, calculated from the rows above | TBD |
| Missing usage or unpriced token classes | TBD; label the result an estimate if any are missing |

## Short student-written section checklist

Ruochen's 80–100-word `Token cost` section should identify the calls actually
observed, state the formula and rate source, give one measured task's USD total,
and say whether policy embeddings were precomputed or charged during that run.
If no real run has occurred, use `TBD` rather than presenting planned values as
results. The `Usage` schema merged in PR #3 has one `model` field and aggregate
token totals. That is insufficient to price a task accurately if extraction,
Investigator, Critic, and embeddings use different models or rates. Andrew's
provider adapter should retain per-call model IDs, billable token classes, stage
names, and a run ID in an additional trace or a compatible schema extension.

Optional `Design` facts to verify: the local parser extracts text from PDF pages or
TXT lines and preserves document/page locators; `calculate_cost` uses `Decimal`
instead of asking the model to compute totals. This describes the current modules
but is not submission prose.
