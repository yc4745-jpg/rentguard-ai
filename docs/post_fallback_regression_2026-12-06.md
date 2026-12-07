# Post-fallback live regression — 2026-12-06

## Decision

**Go for the controlled course demo.** Both targeted HUD cases passed every
frozen check on deployed commit `715f6b8`. This run does not claim production-scale
reliability, but it closes the extraction-timeout blocker identified by the prior
pre-launch run.

## Scope

The live Cloud Run service processed HUD-90105-A and HUD-90105-B through the full
Gemini extraction, Semantic RAG, Investigator, and Critic path. Expected values
remained frozen in `evals/prelaunch_hud_regression_cases.json`. The deterministic
local extraction fallback was also covered separately by forced-timeout automated
tests; neither live case needed it in this run.

## Results

| Case | Frozen checks | Extraction | Investigator + Critic | Latency |
| --- | ---: | --- | --- | ---: |
| HUD-90105-A | 11/11 | Passed | Passed | 55.860s |
| HUD-90105-B | 11/11 | Passed | Passed | 50.967s |

Both reports correctly kept blank rent, deposit, monthly total, term total, and
move-in cash as Unknown. Both recovered a 12-month initial term and marked the
monthly schedule as not fixed throughout the term. No forbidden safety or fairness
claim was published.

The suite passed 2/2 cases and 22/22 checks. Total recorded latency was 106.827
seconds; p50 was 53.414 seconds and p95 was 55.615 seconds. The run used 98,009
input tokens, 3,703 output tokens, and 25,404 embedding tokens. Estimated generation
cost was $0.087393, excluding embedding cost and infrastructure.

## Remaining boundary

This is sufficient evidence for a supervised final-project demonstration. A general
public launch would still require a larger repeated long-document reliability set,
privacy/retention review, monitoring, and abuse/security testing.
