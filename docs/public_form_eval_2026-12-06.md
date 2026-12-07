# Live public-form evaluation — 2026-12-06

Four unmodified, text-readable government lease templates were run through the
deployed Cloud Run pipeline with `gemini-3.8-flash`, `gemini-embedding-001`, and the
Critic enabled. The image-only Arizona form remained an offline OCR-rejection case.
These are authentic public forms, not executed private leases or a representative
sample of renters' documents.

## Frozen-check result

- Cases passed: 4/4
- Checks passed: 40/40
- p50 recorded pipeline latency: 54.714 seconds
- p95 recorded pipeline latency: 59.143 seconds
- Tokens: 119,599 input, 6,845 output, 48,602 embedding
- Estimated generation cost: $0.115368; embedding cost is tracked separately
- Extraction fallback activations: 0/4
- Critic timeouts using the deterministic authoritative fallback: 2/4

All four reports preserved the one-year term, left blank rent and deposit amounts as
unknown, avoided a term total, marked the monthly result partial, and avoided the
prohibited fairness or safety claims. The NYCHA empty-password PDF completed the full
pipeline after the parser compatibility fix.

## Post-run observation

The first HUD report displayed a known move-in subtotal of `$0.00`. Its report also
marked move-in cash partial and listed rent, deposit, and multiple charges as unknown,
so no cost was treated as complete. Still, `$0.00` can be read by a user as “nothing is
due.” This field was not one of the frozen checks, so the recorded score remains 40/40;
we report it separately instead of changing the labels after seeing the output.

Follow-up: the cost calculator now suppresses a zero move-in subtotal when unresolved
move-in obligations remain and no charge is explicitly due. Recomputing this saved HUD
profile now returns `Unknown`; the original report remains unchanged as an audit record.

The two Critic timeouts did not prevent a report: the deterministic fallback preserved
authoritative costs and unknowns. However, their reports contained only a timeout
question rather than the richer follow-up questions produced in the two completed
Critic runs. Long-form narrative quality therefore remains less reliable than the
structured cost output.
