# Expanded public-document live evaluation — December 7, 2026

## Scope

Five browser runs on deployed RentGuard used four unmodified New York HCR-hosted PDFs: June 2026 RTP-8 renewal, June 2026 RA-LR1 stabilized rider, March 2022 electronic consent, and June 2023 flood sample. The flood sample says it is not officially promulgated by HCR. These are blank public forms, not executed private leases or a representative database.

[The manifest](../evals/expanded_public_cases.json) records exact URLs, revisions, retrieval dates, SHA-256 hashes, parser expectations, and pre-run checks/qualitative notes. Hash/page validation passed for all four files (2, 13, 2, 1 pages). Case five combines renewal, stabilized rider, and flood notice. Expectations were frozen before model runs; prompts and application code were not changed during testing.

Runs used the real upload UI and downloaded JSON, not fixture playback. No address was supplied, so live HPD was not retested. Reports identify Gemini 3.8 Flash; configured embeddings use Gemini Embedding 001. Repository baseline was `1684f73`, following progress-code commit `75f4596`; the deployed revision was not independently captured for each session.

## Frozen scores

| Case | Checks | Recorded pipeline time | Agent path |
|---|---:|---:|---|
| Renewal | 9/9 | 44.913 s | Investigator/Critic completed |
| Flood sample | 9/9 | 40.023 s | Investigator/Critic completed |
| Electronic consent | 9/9 | 12.727 s | RuntimeError; deterministic fallback |
| Stabilized rider | 9/9 | 48.914 s | Investigator/Critic completed |
| Three-file bundle | 9/9 | 61.264 s | Investigator/Critic completed |

**5/5 cases and 45/45 frozen checks passed.** p50 was 44.913 s and p95 58.794 s. Timing sums audit events, excluding upload/rendering. All reports correctly remained partial: actual monetary fields and lease-duration choices are blank.

Checks cover unknown rent, deposit, selected duration, three unknown totals, partial status, and absence of two prohibited phrases. They do not score every fee or clause. Read this pass rate alongside the failures below.

```bash
uv run python -m evals.live_runner \
  --manifest evals/expanded_public_cases.json \
  --reports-dir evals/results/expanded_public_2026-12-07 \
  --output /tmp/rentguard-expanded-summary.json \
  --run-label expanded_public_2026-12-07 \
  --evaluation-kind public_form
```

## Additional findings, outside the frozen score

1. **Conditional/per-unit fees became definite amounts in two outputs.** The stabilized rider and bundle show a known $20 background-check fee and known one-time $10 window-guard fee. Source page 11 describes a maximum background-check charge and a per-guard amount. Neither an incurred fee nor guard count is established. Totals stayed Unknown, but the individual fee display is too definite. This is a material extraction/presentation failure. Critic did not catch it; numeric publication validation does not fully validate all profile fees.
2. **Insufficient information looks reassuring.** Flood and consent reports show “Lower review attention” and no major unresolved cost/conflict signal despite all monetary fields being unknown. A partial banner is present, but the summary should account for insufficient input and degraded review. Observed in the UI; reproducible with `review_assessment` and the saved reports.
3. **Consent agent review failed.** Extraction retained voluntary consent and written opt-out, but `investigate_core` recorded RuntimeError after 8.317 s and used fallback. The report does not establish the underlying provider cause. This was not a recorded timeout and is not a full-agent success.
4. **The bundle preserved sources but generated no clarification questions.** All three filenames and 16 original pages are present; renewal/flood clauses were retained. However, questions are empty despite unresolved rent and dates.

Positive qualitative observations: renewal left one/two-year choice unresolved and retained the response deadline; flood left hazard status unresolved and retained the insurance warning; consent retained voluntary participation/opt-out. These were reviewed after the run, not counted as additional independent holdout checks.

## Usage and decision

Usage: 159,746 input, 5,888 output, and 31,969 embedding tokens. The scorer's historical generation-only formula estimates $0.141890; this excludes embedding charges, infrastructure, and unresolved thinking/cache accounting and is not an invoice.

Coverage now includes eight distinct readable public PDFs across both public-form batches, plus this new bundle. Results strengthen evidence for unknown-field handling and source preservation while exposing real errors. Do not claim 100% real-lease accuracy. Next priorities: conditional/per-unit fees and insufficient-information summaries, followed by regression tests for these failures. Keep original artifacts unchanged and report fixes separately.
