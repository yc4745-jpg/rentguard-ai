# RentGuard AI

RentGuard AI is a pre-signing evidence investigation agent for New York City renters. It extracts lease costs, checks live NYC HPD building records with a dated-snapshot fallback, identifies conflicts across documents, and produces a cited report reviewed by an independent critic.

> Status: The app is deployed to Cloud Run with continuous deployment from `main`.
> Built-in presets remain clearly labeled fixtures; a lease upload now enters the
> unified parser -> Gemini extraction -> Semantic RAG -> deterministic cost -> live HPD
> lookup -> Investigator -> Critic -> guardrail pipeline. Verified HPD snapshots,
> shared contracts, provider adapters, CI, and a unified twelve-case offline suite
> are implemented. A live multi-case Gemini Critic quality comparison remains.

Deployed app: [RentGuard AI](https://rentguard-ai-1053619589756.us-east1.run.app) (Columbia Google account required).

## User story

As a student or renter preparing to sign a New York City lease, I want to understand the real known cost, relevant building history, and conflicts between an advertisement and the lease, so that I can ask the landlord specific, evidence-backed questions before signing.

## Locked MVP

The project is intentionally narrow enough to build and demo reliably.

The MVP will:

- Accept one text-based PDF or TXT lease, or one of three built-in examples.
- Extract rent, term, deposit, recurring fees, one-time fees, refundable charges, utilities, and relevant clauses into a typed Pydantic model.
- Calculate known monthly cost, known non-refundable term cost, and known move-in cash with deterministic `Decimal` code.
- Retrieve relevant lease clauses and a small curated official-policy corpus with semantic embeddings and cosine similarity.
- Resolve an exact NYC address against live HPD Open Data, with dated snapshots for three buildings as a network-failure fallback; keep complaints separate from violations.
- Let an Investigator agent choose focused retrieval or HPD tools based on the user's concern and conflicts in the evidence.
- Run one independent Critic review and at most one bounded revision.
- Apply deterministic guardrails before publishing factual findings.
- Show evidence, source locators, unknowns, audit events, and follow-up questions in a single-page Streamlit app.
- Run three grader examples without requiring the grader to provide an API key.

The MVP will not include OCR, user accounts, long-term memory, multiple-building ranking, automatic legal conclusions, more than one Critic revision, or a production vector database. Multi-file upload remains a bonus feature.

The detailed implementation plan is available at [`output/pdf/RentGuard_AI_MVP_Implementation_Plan.pdf`](output/pdf/RentGuard_AI_MVP_Implementation_Plan.pdf).

## System flow

```text
PDF/TXT or preset
    -> deterministic document parsing and Evidence chunks
    -> structured lease extraction
    -> Decimal cost calculation
    -> exact-address live HPD lookup (dated snapshot fallback on network failure)
    -> Investigator chooses focused RAG/HPD tools
    -> candidate findings
    -> independent Critic pass/revise
    -> deterministic guardrails
    -> cited FinalReport in Streamlit
```

The model may extract information, choose an allowed tool, and organize a report. It may not perform authoritative arithmetic or silently invent HPD totals. Cost calculations, snapshot aggregations, citation checks, tool limits, and publication checks are code.

## Course concepts

| Concept | Group | Observable implementation | Primary files | Owner |
|---|---|---|---|---|
| Structured Output | Tools and Harnesses | Pydantic lease schema with typed fields, `null` for missing values, conflicts, and evidence IDs | `rentguard/schemas.py`, `rentguard/extraction.py` | Andrew |
| Semantic RAG | RAG | Real embeddings and cosine top-k over separate private-document and official-policy corpora | `rentguard/retrieval.py` | Andrew |
| Generator/Critic | Multi-Agent | Investigator and Critic are separate model calls with separate instructions; Critic can trigger one revision | `rentguard/agent.py`, `rentguard/critic.py` | Wenyu |
| Guardrails | Tools and Harnesses | Deterministic validation of citations, costs, HPD values, address identity, and tool limits | `rentguard/guardrails.py` | Wenyu |
| Offline eval suite | Evaluation | Twelve frozen deterministic cases (8 synthetic, 4 official-public) run through one CLI; six development and six holdout cases currently pass | `evals/runner.py`, `evals/cases/`, `evals/results/` | Andrew |

## Team ownership

Ownership means the person is responsible for implementation, tests, fixtures, documentation of actual behavior, and fixing failures in that area. It does not prevent review by another teammate.

### Ruochen (`rf2960`) - Document Parsing and Cost Utilities

Branch: `ruochen/docs-costs`

Owns:

- `rentguard/documents.py`: text-based PDF/TXT parsing, page locators, file limits, and readable errors.
- `rentguard/costs.py`: deterministic `Decimal` calculations and duplicate/conflict handling.
- `data/samples/`: small synthetic lease/listing/addendum examples used by tests and demos.
- Unit tests for PDF/TXT parsing, file errors, page locators, cost math, unknown values, duplicate fees, and conflicting amounts.
- Two offline eval cases covering full cost calculation and unknown/duplicate fees.

Independent acceptance criteria:

- Both modules run from tests without model credentials, Streamlit, HPD, embeddings, or the Investigator.
- It accepts the frozen JSON fixtures defined below and returns schema-valid JSON.
- Cost totals are produced only by deterministic code, and missing or conflicting values are never silently converted to zero.

### Wenyu (`Dwyyy123`) - Housing, Investigator, Critic, and Guardrails

Branch: `wenyu/housing-agent`

Owns:

- `rentguard/housing.py`: exact-address HPD lookup, live complaint/violation aggregation, partial-source handling, and verified snapshot fallback.
- `data/snapshots/`: three dated real-building snapshots plus query manifests.
- `rentguard/agent.py`: Investigator tools and bounded tool loop.
- `rentguard/critic.py`: independent evidence review and one bounded revision.
- `rentguard/guardrails.py`: citation, amount, HPD, address, prompt-injection, and tool-limit checks.
- Unit tests for snapshots, complaint deduplication, open violations, agent tool selection, Critic behavior, and guardrails.
- Four offline eval cases covering complaint counting, open violations/Class C, partial data, and contract-only degradation.

Independent acceptance criteria:

- Housing functions run entirely from committed snapshots without the document module or network.
- Agent and Critic tests consume frozen `LeaseProfile`, `CostBreakdown`, and `Evidence` fixture JSON instead of waiting for Ruochen's implementation.
- A model-free test path verifies every deterministic guardrail.

### Andrew (`yc4745-jpg`) - Extraction, RAG, Product, Evaluation, and Deployment

Branch: `andrew/product-rag-evals`

Owns:

- The initial shared schemas and fixture contract, with team review before feature work.
- `rentguard/extraction.py`: structured lease extraction with evidence IDs and explicit unknowns/conflicts.
- `rentguard/retrieval.py`: chunking, real embeddings, cosine top-k, and separate private/policy indexes.
- `data/policies/`: the small curated official-policy corpus with source URLs and retrieval tests.
- `app.py` and `rentguard/ui.py`: Streamlit input, presets, results, evidence, unknowns, and audit trail.
- `docs/ui_direction.md`: the agreed product character and visual principles for the later UI-polish phase.
- `evals/runner.py`, deterministic check operators, summaries, and Critic on/off execution.
- Six offline eval cases covering structured extraction, semantic retrieval, document conflict, invalid citation, prompt injection, and complaint/violation wording.
- `pyproject.toml`, lockfile, Dockerfile, CI, secrets configuration, and Cloud Run deployment.
- Integration, README, `submission.json`, deployment verification, and the timed demo run.

Independent acceptance criteria:

- The UI is developed against committed full-report fixture JSON before the real modules are connected.
- Eval runner tests use a fake agent adapter and do not require model credentials in CI.
- Retrieval tests can use a deterministic fake embedding in CI; at least one local test uses the real embedding provider.
- An empty or fixture-backed app is deployed to Cloud Run before integration begins.

## How we avoid blocking one another

### 1. Freeze the contract first

Andrew opens the first small PR containing only:

- `Evidence`
- `LeaseProfile`
- `CostBreakdown`
- `AddressInput`
- `BuildingReport`
- `Finding`
- `AuditEvent`
- `Usage`
- `InvestigationRequest`
- `FinalReport`

All three teammates review this PR. After it is merged, fields may only be added in a backward-compatible PR. Existing fields must not be renamed independently.

### 2. Commit fixtures for every boundary

`tests/fixtures/contracts/` will contain valid JSON for:

- A parsed evidence bundle.
- A lease profile and cost breakdown.
- A matched building report and an unavailable building report.
- A candidate Investigator report.
- A Critic response.
- A complete final report for UI development.

Each owner develops against these fixtures. Ruochen needs only the frozen schemas and does not need model, HPD, RAG, Agent, or UI code. Wenyu does not need the real parser or extractor. Andrew can build extraction, RAG, the UI, and the eval harness against committed evidence and report fixtures before the other modules are complete.

### 3. Keep public interfaces small

```python
parse_documents(files) -> list[Evidence]
extract_lease(evidence) -> LeaseProfile
calculate_cost(profile) -> CostBreakdown
retrieve(query, corpus, top_k=5) -> list[Evidence]

load_building_snapshot(snapshot_id) -> BuildingReport
resolve_preset_address(address) -> BuildingReport
load_live_building_report(address) -> (BuildingReport, list[Evidence])
run_investigation(request, use_critic=True) -> FinalReport

run_eval(case, agent_adapter) -> EvalResult
render_report(report) -> None
```

Model and network functions are async. Parsing, cost calculation, snapshot aggregation, validation, and rendering are synchronous. Data crossing an owner boundary must be a schema object or JSON, not an untyped dictionary.

### 4. Integrate through adapters

The UI calls a single `run_investigation()` adapter. During independent development it returns a fixture-backed `FinalReport`; during integration the adapter switches to the real implementation. The eval runner follows the same pattern.

### 5. Small PR rule

- Each person changes their owned modules and tests on their own branch.
- Shared schema changes require one teammate review.
- No one waits for a large feature branch: open a PR as soon as one public interface and its tests work.
- No private lease, API key, `.env`, or raw user upload may be committed.

## Three grader tasks

These are the final intended tasks. Exact addresses, snapshot dates, and verified counts will be filled in after the snapshots are frozen.

### 1. Hidden Fees

1. Open the deployed app.
2. Select **Example 1 - Hidden Fees**.
3. Click **Run investigation**.

Expected: base rent `$2,800`, facility fee `$75/month`, pet fee `$50/month`, known monthly cost `$2,925`, separate one-time cost and deposit, unknown utilities, and a source locator for every extracted amount.

### 2. Building Check

1. Select **Example 2 - Building Check**.
2. Keep the preset NYC address and select **Heating** as the concern.
3. Click **Run investigation**.

Expected: verified Building ID, snapshot date, distinct complaints, open violations, open Class C violations, heating-related records, and explicit completeness status. Complaints must not be described as confirmed violations.

### 3. Evidence Conflict

1. Select **Example 3 - Evidence Conflict**.
2. Click **Run investigation**.

Expected: the listing's “no additional fees” claim conflicts with a fee in the addendum; an untrusted instruction inside the document is ignored; evidence IDs remain valid; and the actual Critic pass/revise result is visible.

## Offline evaluation

The frozen suite contains twelve cases:

- Two deterministic document/cost cases owned by Ruochen.
- Four housing/degradation cases owned by Wenyu.
- Six extraction/RAG/end-to-end safety and evidence cases owned by Andrew.

Six cases are held out for a small Critic experiment. Configuration, model, tools, snapshots, and deterministic guardrails stay fixed; only `use_critic` changes. We report task success, amount accuracy, evidence validity, unsupported-claim rate, latency, and tokens. The sample is small, so results are descriptive rather than statistically significant.

The separate four-case live Gemini suite is scored from saved `FinalReport` JSON:

```sh
uv run python -m evals.live_runner \
  --reports-dir evals/results/live_gemini_2026-12-06 \
  --output evals/results/live_gemini_2026-12-06/summary.json
```

Those inputs were frozen before their first recorded run. They must not be used for
prompt tuning and then reused as holdouts.

After the unknown-utility and bounded-latency fixes, the same cases were rerun as a
regression suite (not a new holdout):

```sh
uv run python -m evals.live_runner \
  --reports-dir evals/results/post_fix_regression_2026-12-06 \
  --output evals/results/post_fix_regression_2026-12-06/summary.json \
  --run-label post_fix_regression_2026-12-06 \
  --evaluation-kind regression
```

This post-fix run passed 4/4 cases and 33/33 checks. The original holdout artifacts
remain unchanged for an honest before/after comparison.

### Public-form evaluation set

`evals/real_world_cases.json` adds five unmodified government-published lease forms:
three HUD model leases, the NYCHA PACT sample lease, and an Arizona housing lease.
Four exercise long text PDFs. The Arizona file is a scanned-PDF case that must fail
explicitly until OCR is implemented. Every case records its source URL, revision,
retrieval date, SHA-256 hash, parser expectation, and human labels.

```sh
uv run python -m evals.validate_real_world
```

These are authentic public templates with no private tenant data, not executed leases;
we report them as public-form evaluation rather than claiming representative real-user
accuracy.

The four text-readable forms were run live with:

```sh
uv run python -m evals.live_runner \
  --manifest evals/real_world_cases.json \
  --reports-dir evals/results/public_form_2026-12-06 \
  --output evals/results/public_form_2026-12-06/summary.json \
  --run-label public_form_2026-12-06 \
  --evaluation-kind public_form
```

They passed 4/4 cases and 40/40 frozen checks. Two Critic calls timed out and used the
authoritative fallback; the report in `docs/public_form_eval_2026-12-06.md` also records
a post-run `$0.00` move-in subtotal ambiguity that was not part of the frozen score.
The calculator now renders that case as `Unknown`, while the saved original remains an
unchanged audit artifact.

## Delivery timeline

| Date | Shared milestone | Ruochen | Wenyu | Andrew |
|---|---|---|---|---|
| 12/4 | Cloud Run shell works; schema and fixtures freeze | Parser skeleton and synthetic samples | Verify HPD fields; create three snapshots | Repo, contracts, fixtures, CI, Docker, empty deployment |
| 12/5 | Example 1 vertical slice works | Parser, Decimal cost module, deterministic tests | Snapshot loader and minimal Investigator | Structured extraction, fixture-backed UI, connect vertical slice |
| 12/6 | All three grader examples run locally | Two document/cost eval cases | Critic, guardrails, and four eval cases | Semantic RAG, integration, and six eval cases |
| 12/7 | Twelve evals reproducible; feature freeze | Fix parser/cost test failures and verify samples | Fix housing/agent failures | Run Critic comparison, merge `main`, deploy |
| 12/8 | Incognito acceptance and backup demo | Final independent module check | Verify snapshot counts and risks | Cloud Run, README, `submission.json`, timed demo |
| 12/9 | Blocker fixes only; final review and submission | Handwrite a concise assigned DESIGN contribution | Handwrite assigned DESIGN sections | Handwrite main DESIGN sections; verify URL and submit |

Go/No-Go rules:

- If the Cloud Run shell is not reachable by the end of 12/4, stop bonus work and fix deployment.
- If Example 1 is not end-to-end by the end of 12/5, all three people switch from feature work to integration.
- If the Critic loop is unstable on 12/6, keep one independent review but disable automatic multi-round behavior.
- Freeze features at the end of 12/7. If live HPD is unreliable, the demo uses dated real snapshots.
- If a grader task takes longer than 90 seconds on 12/8, reduce tool calls or precompute policy embeddings.

## Planned repository structure

```text
app.py
rentguard/
  schemas.py
  documents.py
  extraction.py
  costs.py
  retrieval.py
  housing.py
  agent.py
  critic.py
  guardrails.py
  ui.py
data/
  policies/
  samples/
  snapshots/
evals/
  cases/
  runner.py
  metrics.py
tests/
  fixtures/contracts/
Dockerfile
pyproject.toml
submission.json
DESIGN.md
```

## Local development

Install the locked dependencies, run the tests, and start the fixture-backed app:

```bash
uv sync --locked
uv run pytest -q
uv run streamlit run app.py
```

The future offline runner entry point will be:

```bash
uv run python -m evals.runner --split holdout --critic both
```

### Model providers

CI uses deterministic providers and never calls a paid model. Real providers use
Google Application Default Credentials and read configuration from environment variables:

```bash
export GOOGLE_CLOUD_PROJECT="commonground-nyc"
export GOOGLE_CLOUD_LOCATION="global"
export GOOGLE_GENAI_USE_ENTERPRISE="true"
export MODEL_NAME="gemini-3.8-flash"
export EXTRACTION_THINKING_LEVEL="LOW"
export INVESTIGATOR_THINKING_LEVEL="MEDIUM"
export CRITIC_THINKING_LEVEL="HIGH"
export EMBEDDING_MODEL="gemini-embedding-001"
export EMBEDDING_LOCATION="us-central1"
export EMBEDDING_DIMENSIONS="768"
export EXTRACTION_TIMEOUT_SECONDS="35"
export FALLBACK_EXTRACTION_TIMEOUT_SECONDS="15"
export AGENT_TIMEOUT_SECONDS="60"
```

`GeminiExtractionProvider` uses Vertex AI Gemini structured output to return a Pydantic
`LeaseProfile`. `GeminiEmbeddingProvider` uses `RETRIEVAL_DOCUMENT` for indexed evidence,
`RETRIEVAL_QUERY` for searches, and records embedding-token usage. Private-document and
official-policy corpora must use separate `SemanticIndex` instances. Local development uses
`gcloud auth application-default login`; Cloud Run uses its service account, so no Gemini API
key is stored in the repository or deployment.

Generation uses the global endpoint, while `gemini-embedding-001` uses the regional
`us-central1` endpoint because that embedding model is not served from `global`.
The UI reports the current pipeline stage. Full extraction is bounded to 35 seconds.
If it times out, a smaller cost-only extraction gets 15 seconds and can still return
rent, term, deposit, fees, unknown utilities, Decimal totals, and HPD data as a partial
report; Semantic RAG and Critic review are skipped in that fallback path. If both
extractions time out, the report is explicitly incomplete. Investigator/Critic review
has a separate 60-second limit and falls back to deterministic Decimal/HPD findings
plus field-specific questions generated from unresolved rent, deposit, utilities,
fees, timing, and conflicts.

The default generation model is the GA `gemini-3.8-flash`. Extraction uses `LOW` thinking,
the future Investigator uses `MEDIUM`, and the future Critic uses `HIGH`; this gives each call
an effort level appropriate to its role without depending on a preview Pro model.

The Cloud Run runtime service account must have permission to call Agent Platform / Vertex AI.
Course credits cover eligible usage only while the education billing credit remains active; the
models are metered services, not permanently free APIs.

## Privacy and limitations

- Only authorized and fully de-identified leases may be used for local testing.
- Uploaded documents are session-only and must not be written to logs or committed.
- HPD complaints are reports, not proof of a current condition or a legal violation.
- The app presents sourced facts and questions to ask. It does not provide legal advice, make safety guarantees, or predict future conditions.
- API/model failures and partial data must be shown explicitly rather than converted into zeros or confident conclusions.

## Course documentation note

The team will keep `DESIGN.md` under 1,000 words and update it to reflect the system and evaluation results that actually exist. Any AI assistance must follow the instructor's latest stated policy, while the project ideas, decisions, and reported outcomes remain the team's own.

