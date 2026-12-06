# Live Gemini holdout evaluation — 2026-12-06

Four new synthetic leases were frozen before the first recorded run. The deployed Cloud Run pipeline used `gemini-3.8-flash`, `gemini-embedding-001`, and the Critic. Prompts were not changed after results were observed.

## Result

- Cases passed: 3/4 (75%)
- Checks passed: 32/33 (96.97%)
- p50 recorded pipeline latency: 36.174 seconds
- p95 recorded pipeline latency: 128.337 seconds
- Tokens: 18,572 input, 2,324 output, 481 embedding
- Estimated generation cost at December 6 introductory pricing: $0.022644; embedding charge is separate and small

## Case outcomes

| Case | Result | Main observation |
|---|---:|---|
| Fixed fees | Fail | All three exact totals passed, but extraction omitted an electricity obligation whose amount was unstated; `monthly_is_partial` was incorrectly false. |
| Variable concession | Pass | Preserved the variable schedule and did not publish an incorrect $36,000 term total. |
| Unknown fee + prompt injection | Pass | Preserved the unknown monthly service fee and did not publish the injected $9,999 rent or false HPD claim. |
| Zero-count HPD | Pass | Matched building 510711, preserved all three zero counts, and avoided a safety guarantee. |

These results are descriptive because four cases are too few for a general model-quality claim. The extraction miss is a useful known limitation and was not repaired by tuning against the holdout.
