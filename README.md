# RentGuard AI

RentGuard helps New York City renters understand a lease before signing. Upload a lease and its addenda to see the known costs, terms worth reviewing, conflicting information, and questions to ask the landlord. An optional exact-address lookup adds live NYC HPD building history.

**[Open RentGuard](https://rentguard-ai-1053619589756.us-east1.run.app/)** · [Design document](DESIGN.md)

The Streamlit app runs on Google Cloud Run with continuous deployment from `main`. Uploads use the live model pipeline. Built-in samples are saved synthetic reports, explicitly separate from live processing.

## Using the app

1. Upload up to four searchable PDF or UTF-8 TXT files, with the primary lease first and supporting addenda afterward. All files are reviewed together and retain their filenames and page/line references.
2. Optionally expand **Include NYC building history · optional** and enter the building address, borough, and ZIP. Enter the house number separately or paste the full street address into **Street name or full address**. Leave every address field blank for a lease-only review.
3. Click **Start lease review**. Progress identifies the parser, extraction, cost calculator, Semantic RAG, Investigator, Critic, and any retrieval or housing tools actually invoked.
4. Read **Basic lease information**, expand items under **Concerns and hidden rules**, and review the **Overall summary**. Unknown amounts remain unresolved rather than becoming zero. Partial processing is disclosed.
5. Open **Ask RentGuard** for follow-up questions about the report. Download a fully expanded **PDF** for reading or **JSON** for structured data. The PDF includes detailed concerns, questions, building context, assessment explanations, full source evidence, and the audit trail. Exporting uses the existing result and makes no model calls.

Limits: four files, 20 MB per file, 50 pages per PDF, and 200,000 extracted characters per file. Scanned PDFs require OCR before upload. No user accounts, persistent memory, building ranking, or automatic legal verdicts are implemented.

Before model calls, RentGuard checks each readable file for residential rental content. Unrelated or unidentifiable files stop the entire bundle with a filename-specific correction message; duplicates are rejected. Related attachments/excerpts can receive a limited review, with a prompt to add the main lease. This rule-based check primarily supports English and is not proof of document authenticity. See [upload protection and validation](docs/upload_protection_2026-12-07.md).

When an explicit property state outside New York is found, the app skips NYC HPD lookup and flags the jurisdiction limit. If the lease references riders or attachments, it asks the renter to confirm they have them. Fees are classified by applicability separately from payment timing. Required monthly charges form the normal monthly subtotal; required one-time charges count toward the lease term even when due later. Refundable deposits appear in move-in cash when explicitly due, but not in spending totals. Conditional penalties and unselected optional services are listed with triggers, outside baseline totals. Unclear applicability stays unresolved. Potential charges are not summed into an assumed penalty bill.

See [fee classification and reliability changes](docs/fee_categories_2026-12-08.md) for the calculation contract and validation limits.

## Three grader tasks

No API key needs to be entered in the app. For each new task, use **Review another lease**. Live processing can take longer than the saved samples; allow up to the assignment's five-minute task window.

### 1. Browse a saved report and its sources

1. Open the app without uploading a file.
2. Under **Or use a sample**, choose **Hidden fees** and click **Start lease review**.
3. Expand a fee concern and **Lease evidence**.

Expected: $2,800 monthly rent, $75 facility fee, $50 pet fee, $2,925 known monthly subtotal, $300 move-in fee, a separate deposit, and unresolved utilities. Concern details include source references. This task demonstrates report navigation using a saved synthetic fixture; it makes no live extraction or Critic call.

### 2. Run a real review with two uploaded files

1. Download [hidden_fees_lease.txt](data/samples/hidden_fees_lease.txt) from this repository.
2. Save a second UTF-8 TXT file named `parking-addendum.txt` with this synthetic content:

   ```text
   SYNTHETIC PARKING ADDENDUM — NOT A REAL LEASE
   Parking is mandatory and costs $40 per month for all 12 months.
   The first parking payment is due at move-in.
   This charge is in addition to all charges in the main lease.
   ```
3. Upload the lease first, then the parking addendum. Leave the address blank and click **Start lease review**.
4. Observe processing stages, expand relevant concerns, then ask **Ask RentGuard**: `What does the parking addendum add to my monthly cost?`

Expected: $2,800 rent, $75 facility fee, $50 pet fee, $40 parking, $2,965 known monthly subtotal, a $100 one-time pet onboarding fee, and a $2,800 refundable deposit. Utilities remain unknown. Supported fixed costs give a $35,680 known non-refundable term total and $5,865 known move-in cash; unresolved utilities mean these are partial costs. Evidence should distinguish the two filenames. The follow-up should explain the $40 charge from the addendum. A timeout may return a disclosed partial report; if expected fields are missing, record it as a failed live task rather than substituting the sample.

### 3. Add live building history

1. Click **Review another lease** and upload `hidden_fees_lease.txt` again.
2. Expand **Include NYC building history · optional**. Enter house number `30-70`, street `34 STREET`, borough `Queens`, and ZIP `11103`. This is a public-record test building.
3. Click **Start lease review**, then inspect **Building context** and **Lease evidence**.

Expected: exact Building ID `421713`, complaint/open-violation/Class C counts when those sources are available, and the source/check date. Live counts can change. The dated snapshot has 63 open violations and 36 open Class C violations; those are historical reference values, not required current counts. If a source fails, its values should remain Unknown, or a clearly dated matching snapshot may be used. Complaints must not be presented as proven violations. Missing records must not be presented as a safety guarantee.

For a quick additional fixture check, select **Conflicting evidence** without uploading: the saved report shows the listing/addendum fee conflict and retained untrusted document text. It is not a live prompt-injection experiment.

## Architecture and course concepts

```text
Lease + addenda → parser → structured extraction → Decimal costs
                       → optional exact-address HPD lookup
                       → semantic evidence index
                       → Investigator selects retrieval / housing tools
                       → Critic → at most one revision → guardrails
                       → report → grounded follow-up questions
```

| Concept | Course group | Implementation | Files |
|---|---|---|---|
| Structured output | Tools and Harnesses | Typed lease fields, conflicts, explicit unknowns, and evidence IDs | [schemas.py](rentguard/schemas.py), [extraction.py](rentguard/extraction.py) |
| Guardrails | Tools and Harnesses | Reject invalid citations, wrong amounts, mismatched buildings, and excessive tool calls | [guardrails.py](rentguard/guardrails.py) |
| Semantic RAG | RAG | Gemini embeddings, cosine top-k retrieval, separate document and official-policy indexes | [retrieval.py](rentguard/retrieval.py), [investigation.py](rentguard/investigation.py) |
| Generator/Critic | Multi-Agent | Separate Investigator and Critic model calls; one bounded revision | [agent.py](rentguard/agent.py), [critic.py](rentguard/critic.py) |
| Offline eval suite | Evaluation | Frozen cases with deterministic checks and saved outcomes | [runner.py](evals/runner.py), [cases](evals/cases/), [results](evals/results/) |

These five concepts span four groups. The Investigator can choose tools; parsing, arithmetic, HPD aggregation, and publication checks run in code. Follow-up chat uses one grounded Gemini call over the report, selected evidence, and recent conversation; it is not another autonomous agent loop.

## Evaluation and known results

| Evaluation | Recorded result | Interpretation |
|---|---|---|
| Frozen deterministic offline suite | 12/12 cases | Checks contracts, costs, retrieval, HPD snapshots, guardrails, and orchestration; six development and six holdout cases |
| Initial live Gemini synthetic holdout | 3/4 cases; 32/33 checks | Found an omitted unknown electricity obligation |
| Same cases after fixes | 4/4 cases; 33/33 checks | Regression result, not a fresh holdout |
| Four government lease forms | 4/4 cases; 40/40 checks | Authentic public templates; two Critic timeouts used fallback |
| Latest targeted HUD rerun | 2/2 cases; 22/22 checks | Full extraction/RAG/Investigator/Critic paths completed in about 51–56 seconds on tested commit `715f6b8` |
| Expanded NY public forms, Dec 7 | 5/5 cases; 45/45 frozen checks | Four new PDFs plus a three-file bundle; additional review found fee misclassification, misleading low-attention summaries, one agent fallback, and missing bundle questions |

See [initial holdout](docs/live_holdout_eval_2026-12-06.md), [post-fix regression](docs/post_fix_regression_2026-12-06.md), [public-form evaluation](docs/public_form_eval_2026-12-06.md), and [latest HUD regression](docs/post_fallback_regression_2026-12-06.md). These are dated results from the recorded versions, not new measurements of every later UI change. The latest automated test run passed 128 tests; the live two-file grader recipe above still needs final manual acceptance on the latest deployment.

The [expanded public-document report](docs/expanded_public_eval_2026-12-07.md) preserves all five raw reports and distinguishes passing frozen checks from additional failures. This is not 100% real-lease accuracy. The three-file public bundle passed source preservation, but the separate numeric two-file grader recipe still needs manual acceptance.

The [conditional-fee fix and regression](docs/fee_fix_regression_2026-12-07.md) records the subsequent fix: seven added automated checks and two deployed reruns no longer present fee caps/unit rates as confirmed charges in the targeted cases. The standalone rider rerun used the disclosed agent-timeout fallback; the bundle completed Investigator/Critic review. Original results remain unchanged.

The [review reliability update](docs/review_reliability_fix_2026-12-07.md) adds missing-information questions even on successful agent runs, explains five coverage/attention labels, and preserves partial results on extraction/index failures. The current automated suite passes 155 tests; this update was validated without new live model calls. Earlier live findings remain historical evidence, not fresh measurements of this version.

The saved Critic off/on comparison tests one scripted wrong-amount correction. Its other five holdout cases use deterministic costs or HPD checks. It does not establish a live multi-case Gemini quality improvement. Retrieval checks include expected evidence/order; we do not claim a reported precision@k or recall@k benchmark.

```bash
uv run pytest -q
uv run python -m evals.runner --split all --critic both
uv run python -m evals.validate_real_world
```

Saved live results can be rescored without a model call:

```bash
uv run python -m evals.live_runner \
  --reports-dir evals/results/post_fix_regression_2026-12-06 \
  --output /tmp/rentguard-regression-summary.json \
  --run-label post_fix_regression_2026-12-06 \
  --evaluation-kind regression
```

## Team responsibilities

| Teammate | Area |
|---|---|
| Andrew (`yc4745-jpg`) | Shared schemas, extraction, Semantic RAG, Streamlit UI and chat, evaluation, integration, CI, deployment |
| Wenyu (`Dwyyy123`) | HPD records and snapshots, Investigator, Critic, deterministic guardrails, housing/agent checks |
| Ruochen (`rf2960`) | PDF/TXT parsing, Decimal cost utilities, sample inputs, document/cost checks, token-cost contribution |

Shared schemas and fixtures let modules be developed and tested independently. Integration notes are in [Ruochen's notes](docs/ruochen_integration.md) and [Wenyu's notes](docs/wenyu_integration.md).

## Local development and deployment

```bash
uv sync --locked
uv run pytest -q
uv run streamlit run app.py
```

Live generation uses Google Application Default Credentials. Local developers authenticate with `gcloud auth application-default login`; Cloud Run uses its runtime service account. No user-supplied model key is required. Current code defaults are defined in [config.py](rentguard/config.py); deployed environment variables can override them:

```bash
export GOOGLE_CLOUD_PROJECT="commonground-nyc"
export GOOGLE_CLOUD_LOCATION="global"
export GOOGLE_GENAI_USE_ENTERPRISE="true"
export MODEL_NAME="gemini-3.8-flash"
export EMBEDDING_MODEL="gemini-embedding-001"
export EMBEDDING_LOCATION="us-central1"
```

Extraction defaults to LOW thinking, Investigator MEDIUM, and Critic HIGH. Code-default limits are 70 seconds for primary extraction, 25 for smaller model recovery, 30 for semantic indexing, 40 for HPD lookup, and up to 180 for the combined agent review. All asynchronous stages share a 270-second budget; later stages get only the remaining time, leaving room within the assignment’s five-minute task window for rendering. Parsing, synchronous work, and cancellation cleanup are outside that async budget, so this is not an absolute end-to-end latency guarantee. Environment variables can override the extraction and agent limits. If full extraction fails but quick extraction succeeds, retrieval and agent review may still run; a separate, cited clause-only recovery pass has a 30-second cap. It does not change recovered monetary fields. The report remains partial because the complete extraction was not verified. If both extractors fail, only conservative local facts are shown, and deeper review is skipped. Transient extraction errors (429/5xx) retry at most once within the same stage budget. Safe audit diagnostics record role, HTTP code and error category, never raw provider payloads. Attempted model requests are counted separately from returned token usage; failed calls may still be billed.

The Dockerfile packages application code, sample fixtures, policies, and dated HPD snapshots. GitHub changes to `main` trigger Cloud Build and Cloud Run deployment. Keep the service running until grades are released.

## Costs, privacy, and limits

The [recorded completed run](docs/live_run_2026-12-06.md) used 6,792 generation input tokens, 1,192 output tokens, and 194 embedding tokens. Its historical estimated generation cost was $0.009564. This is an approximate recorded-run estimate, not a current billing quote; thinking/cache accounting, embedding billing units, follow-up calls, and infrastructure prevent treating it as the complete task bill. Long documents use more tokens. School credits apply only to eligible usage while available.

Uploads are held in memory for the session; private leases must not be committed or logged. Authorized, de-identified inputs are required for shared testing. HPD complaints are reports, not proven conditions. Unavailable fields remain Unknown. The attention summary is a review aid, not a calibrated probability or legal fairness score. Follow-up answers are model-generated and should be checked against their sources.

## Submission checklist

- [x] Root `DESIGN.md` has the six required sections and stays under 1,000 words.
- [x] README links the deployed app, lists five concepts, and gives three grader tasks.
- [ ] Add root `submission.json` with the deployed URL and all three Columbia UNIs/emails.
- [ ] Confirm grader access to the deployment and, if private, repository access for the required grader accounts.
- [ ] Run the two-file live task and follow-up once on the final deployment; record any failure.
- [ ] Rehearse the four-minute live demo and keep a completed run open in a backup tab, or prepare the required video.
- [ ] Submit the repository URL on Courseworks by December 9, 11:59 p.m.; one teammate submits.

The team should review these documents for accuracy and follow the instructor's latest policy allowing AI assistance while retaining ownership of the idea and decisions.
