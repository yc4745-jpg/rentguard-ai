# Conditional fee fix and regression — December 7, 2026

## Change

Production code commit `5f501f3` updates full and quick extraction instructions: caps, optional/conditional amounts, and unit prices are not actual agreed fee totals. A cited clause should retain the condition; unknown amounts stay outside known costs.

`extract_lease` also reconciles fee amounts against the cited source sentences, before utility recovery and cost calculation. If every occurrence of the proposed dollar amount is qualified by a recognized cap, condition, or unit-rate phrase, the amount and move-in timing become unknown. The original evidence is retained and a clarification clause is added when needed. It does not compute quantities or make legal judgments. The heuristic is conservative and English/currency-pattern based; it is not a general legal-language parser. Separate unqualified fixed amounts remain usable.

## Automated regression

All 135 tests passed. Seven added test instances cover four types of qualified fees, a fixed fee next to an unrelated cap, and both original erroneous public outputs. Replaying each saved original profile through the extraction reconciliation changes the $20 background-check and $10 window-guard amounts to null without altering the baseline artifact.

```bash
uv run pytest tests/test_extraction.py -q
```

These are deterministic tests of saved model errors, not fresh model-quality scores.

## Deployed browser reruns

Cloud Build `1052fe08` successfully deployed commit `5f501f3`. The same unmodified standalone stabilized rider and three-file public bundle were uploaded through the app after deployment. New reports are saved under `evals/results/fee_fix_regression_2026-12-07/`; originals remain under `expanded_public_2026-12-07/`.

| Run | Fee-specific result | Recorded pipeline time | Agent path |
|---|---|---:|---|
| Stabilized rider | No confirmed $20/$10 fee; amounts kept out of fee totals; $20 cap remains in the cited fee-limit clause | 79.412 s | Agent review timed out at 60.003 s; disclosed deterministic fallback |
| Renewal + stabilized rider + flood notice | No confirmed $20/$10 fee; unknown monetary totals and all three source files retained | 58.336 s | Investigator and Critic completed |

Both model extractions succeeded and chose to describe fee rules rather than emit those two confirmed amounts. Therefore these live runs verify the combined prompt/pipeline behavior; the automated replay tests separately verify that the deterministic guard catches the original bad numeric output. All remaining fee rows in these two live reports have unknown amounts.

This fixes the observed definite-fee error in the two targeted cases. It does not prove every possible condition, legal maximum, or unit price is handled. The bundle still has no clarification questions; the insufficient-information summary issue is also unchanged. Those are separate follow-up issues.
