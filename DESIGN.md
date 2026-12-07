# RentGuard AI Design

## User story

As someone looking to rent a room or apartment in New York City, I want to understand the real cost and terms that may affect me during and after the lease, so I can make an informed decision before signing. Leases can be difficult to interpret, and a normal web search cannot analyze a specific contract. A basic summary may miss hidden fees, conflicting terms, or clauses that need clarification. RentGuard organizes key information and highlights unclear or potentially unfavorable terms with evidence, helping the renter know what questions to ask.

## Design

After the user uploads the lease, RentGuard will calculate the rental cost and search for the corresponding HPD record through the standardized address. Investigator can analyze the tenant's problems based on the existing information and conduct further searches if necessary.
And then the Critic will check whether the conclusion is supported by sufficient evidence and put forward revision suggestions. The investigator can be adjusted based on feedback. Afterwards, the system will delete the content that lacks sufficient evidence to support it in accordance with the rules and finally display the report to the user through Streamlit.

## Evaluation

We evaluate RentGuard with a frozen offline suite of twelve cases: eight synthetic and four official-public. The public inputs are a dated NYC tenant-rights corpus and three independently checked HPD snapshots. The cases cover document locations, exact cost calculation, semantic retrieval, complaint and violation counts, invalid citations, Critic revision, and partial data. Six cases are development cases and six are holdouts. The deterministic suite currently passes 12/12.

Each case records provenance, expected fields, and deterministic checks. We compare exact fee totals, building status, evidence validity, retrieval order, and required or prohibited outputs. A case passes only when all required checks pass. The saved Critic off/on report currently tests one deterministic wrong-amount revision; the other five holdouts are model-free cost or HPD checks. We will report any later live Gemini comparison separately with its model, prompts, tokens, latency, and failures rather than presenting the deterministic result as model quality.

A separate frozen live Gemini holdout used four new synthetic leases with the Critic enabled. Three cases passed and 32/33 checks passed. Variable rent, prompt injection, an unknown service fee, exact costs, and zero-count HPD identity passed. One case failed because extraction omitted an electricity obligation with no stated amount, making the known monthly subtotal appear complete. This small result is descriptive, not a general quality claim.

After fixing that omission and adding bounded latency fallbacks, we reran the same four cases as regression tests, not as a new holdout. All 4 cases and 33/33 checks passed; p95 recorded latency fell from 128.337 to 42.067 seconds in this small, uncontrolled comparison.

We also ran four unmodified government lease templates as a separate public-form evaluation. All 40 frozen checks passed, with p95 latency of 59.143 seconds, but two Critic calls timed out and used the deterministic fallback. One unscored `$0.00` move-in subtotal could be misread despite explicit partial-data warnings; we fixed the calculator to show `Unknown` when unresolved move-in obligations remain.

## Token cost

Token cost: In one completed Cloud Run, which includes lease extraction, investigator calls, and the critic calls, there are 6,792  input tokens, 1,192 output tokens, and 194 embedding tokens. So the overall cost, based on Google’s price, is (6,792 × 0.75 + 1,192 × 3.75 + 194 × 0.15) / 1,000,000, which is about $0.0096. This cost only includes the tokens above we recorded, but does not consider thinking tokens. Also, if you want a run with more investigator calls for revisions, the cost would be more.

## Metrics

If RentGuard were used at scale, we would monitor successful report completion, p50 and p95 latency, model and tool error rates, partial-data responses, and cost per investigation. Quality metrics would include evidence-validation failures, unsupported claims blocked by guardrails, exact amount accuracy, and the percentage of reports revised by the Critic. We would also track which tools fail most often and whether users finish the investigation after receiving a result. Private lease text would not be included in analytics or logs.

## Risks

What I'm most worried about is that when the system can't find the address, tenants will think that this building has no record of violations. So I did two offline tests. If the address cannot be found, the system will display that the data is unavailable. If the number of violations is unknown, the system cannot directly fill in 0. When the address matching fails, the number of violations will be left blank and the report will be incomplete. I have checked the code, but I haven't tested this process in the deployed system yet. We have only tested whether the Critic can correct the monthly rental amount and have not yet tested the situation where address matching fails.
