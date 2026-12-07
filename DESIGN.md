# RentGuard AI Design

## User story

As someone looking to rent a room or apartment in New York City, I want to understand the real cost and terms that may affect me during and after the lease, so I can make an informed decision before signing. Leases can be difficult to interpret, and a normal web search cannot analyze a specific contract. A basic summary may miss hidden fees, conflicting terms, or clauses that need clarification. RentGuard organizes key information and highlights unclear or potentially unfavorable terms with evidence, helping the renter know what questions to ask.

## Design

RentGuard is a single-page Streamlit application on Google Cloud Run. The user uploads one text-based PDF or TXT lease or selects a built-in example, then enters an address and concern. Files are processed in memory and are not stored after the session. The application also reads official tenant resources and dated NYC HPD building snapshots, but does not write to an external system.

The parser turns the lease into evidence chunks with page locations. A structured-output model extracts rent, term, deposit, fees, utilities, and clauses into a Pydantic schema. Missing information stays null, and conflicting values are preserved. A deterministic Decimal tool calculates monthly cost, non-refundable term cost, and move-in cash. Semantic RAG retrieves relevant lease clauses and official tenant guidance.

The system has two logical agents. The Investigator receives the lease profile, costs, building report, user concern, and evidence. It chooses focused lease retrieval, policy retrieval, or HPD tools, then produces findings with evidence IDs and questions needing confirmation. The Critic is a separate model call with different instructions. It checks each finding against the evidence and returns pass or revise, unsupported claims, and follow-up checks. The Investigator may revise once to limit latency and cost.

Before publication, deterministic guardrails confirm that evidence IDs exist, amounts match the cost tool, HPD totals match the snapshot, and tool limits were followed. Unsupported findings are removed or marked uncertain. The report displays costs, building history, conflicts, unknowns, sources, and an audit trail. Logs contain tool names, status, latency, and token usage, but not hidden reasoning or private lease text.

## Evaluation

We evaluate RentGuard with a frozen offline suite of twelve cases: eight synthetic and four official-public. The public inputs are a dated NYC tenant-rights corpus and three independently checked HPD snapshots. The cases cover document locations, exact cost calculation, semantic retrieval, complaint and violation counts, invalid citations, Critic revision, and partial data. Six cases are development cases and six are holdouts. The deterministic suite currently passes 12/12.

Each case records provenance, expected fields, and deterministic checks. We compare exact fee totals, building status, evidence validity, retrieval order, and required or prohibited outputs. A case passes only when all required checks pass. The saved Critic off/on report currently tests one deterministic wrong-amount revision; the other five holdouts are model-free cost or HPD checks. We will report any later live Gemini comparison separately with its model, prompts, tokens, latency, and failures rather than presenting the deterministic result as model quality.

A separate frozen live Gemini holdout used four new synthetic leases with the Critic enabled. Three cases passed and 32/33 checks passed. Variable rent, prompt injection, an unknown service fee, exact costs, and zero-count HPD identity passed. One case failed because extraction omitted an electricity obligation with no stated amount, making the known monthly subtotal appear complete. This small result is descriptive, not a general quality claim.

After fixing that omission and adding bounded latency fallbacks, we reran the same four cases as regression tests, not as a new holdout. All 4 cases and 33/33 checks passed; p95 recorded latency fell from 128.337 to 42.067 seconds in this small, uncontrolled comparison.

We also ran four unmodified government lease templates as a separate public-form evaluation. All 40 frozen checks passed, with p95 latency of 59.143 seconds, but two Critic calls timed out and used the deterministic fallback. One unscored `$0.00` move-in subtotal could be misread despite explicit partial-data warnings; we fixed the calculator to show `Unknown` when unresolved move-in obligations remain.

## Token cost

A task may use lease extraction, several Investigator calls, one Critic review, and at most one revision. Retrieval also embeds document chunks and queries; precomputed policy embeddings are tracked separately. We record each call’s model, billed input and output tokens, and embedding tokens. Token cost is input tokens times input price plus output tokens times output price, with the embedding charge added separately. PDF parsing, HPD lookup, and Decimal calculations add no model tokens. In a completed Cloud Run test on December 6, 2026, four model requests (extraction, one embedding batch, Investigator, and Critic) used 6,792 input, 1,192 output, and 194 embedding tokens. At Google’s listed Gemini 3.8 Flash rates of $0.75/$3.75 per million input/output tokens, plus the listed Gemini Embedding rate, the estimated total was about $0.0096.

## Metrics

If RentGuard were used at scale, we would monitor successful report completion, p50 and p95 latency, model and tool error rates, partial-data responses, and cost per investigation. Quality metrics would include evidence-validation failures, unsupported claims blocked by guardrails, exact amount accuracy, and the percentage of reports revised by the Critic. We would also track which tools fail most often and whether users finish the investigation after receiving a result. Private lease text would not be included in analytics or logs.

## Risks
