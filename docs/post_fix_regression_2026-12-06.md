# Post-fix Gemini regression — 2026-12-06

The four previously frozen live cases were rerun after the unknown-utility and
bounded-latency fixes. This is a regression run, not a new holdout: the cases had
already been observed, and the original reports remain unchanged.

## Result

| Metric | Original holdout | Post-fix regression |
|---|---:|---:|
| Cases passed | 3/4 (75%) | 4/4 (100%) |
| Checks passed | 32/33 (96.97%) | 33/33 (100%) |
| p50 recorded latency | 36.173 s | 29.603 s |
| p95 recorded latency | 128.337 s | 42.067 s |
| Input tokens | 18,572 | 19,008 |
| Output tokens | 2,324 | 2,647 |
| Embedding tokens | 481 | 481 |
| Estimated generation cost | $0.022644 | $0.024182 |

The fixed-fee case now preserves the unstated electricity obligation and marks the
monthly subtotal as partial. The variable-concession case still avoids inventing a
term total, the prompt-injection case still excludes the injected values, and the
HPD case still preserves verified zero counts without making a safety claim.

All four full extraction calls completed in 7.324 seconds or less, so the quick
extraction fallback did not activate in this sample. Its timeout behavior remains
covered by deterministic tests; this run verifies that the new fallback path did
not regress the normal path.

The latency comparison is descriptive: there are only four cases, live model
latency varies, and the before/after runs were not paired under controlled load.
Generation cost uses the same December 6 pricing assumptions as the original
report; embedding cost is tracked separately.
