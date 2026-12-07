# Pre-launch HUD regression — 2026-12-06

## Decision

**No-go for a general public launch; safe for a controlled course demo.** The two
reports stayed fail-closed, but only one of the two long HUD forms completed lease
extraction. Before calling the app publicly reliable, the extraction success rate
on long leases needs another fix and a clean rerun.

## Scope

This targeted regression reran the two public HUD model leases that previously
exposed ambiguous move-in cash and timeout behavior. It used the live Cloud Run
service, Gemini 3.8 Flash, the Critic, and frozen expected values in
`evals/prelaunch_hud_regression_cases.json`. The tested deployment was commit
`a75dc43`, Cloud Run revision `rentguard-ai-00026-rg2`, serving 100% of traffic.

## Results

| Case | Result | Extraction | Critic | Move-in cash | Latency |
| --- | --- | --- | --- | --- | ---: |
| HUD-90105-A | Failed 2/11 checks | Primary timed out at 35.0s; fallback timed out at 15.0s | Not reached | Unknown | 51.389s |
| HUD-90105-B | Passed 11/11 checks | Passed in 8.341s | Passed in 34.826s | Unknown | 45.684s |

The suite passed 20/22 frozen checks (90.9%) and 1/2 cases. HUD-90105-A missed
the expected 12-month term and fixed-monthly flag because extraction produced no
profile. Importantly, it returned a clearly labeled partial report with Unknown
costs and a retry warning instead of inventing values. HUD-90105-B produced four
field-specific follow-up questions and did not need the 60-second Critic fallback.
The deployed UI displayed the new “may take up to 60 seconds” review state.

Total recorded latency was 97.073 seconds. The completed model path used 48,066
input tokens, 1,467 output tokens, and 12,496 embedding tokens. Estimated generation
cost was $0.041551, excluding embedding cost and infrastructure.

## Launch gate

The move-in ambiguity fix is verified. The longer Critic window and specific-question
path are deployed and working. The remaining blocker is extraction availability,
not unsafe publication. The next engineering step is to make the long-document
fallback return a minimally useful structured profile, then rerun this exact suite
without changing its expected values.
