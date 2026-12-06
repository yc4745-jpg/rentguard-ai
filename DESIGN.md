# RentGuard AI Design

## User story

As someone looking to rent a room or apartment in New York City, I want to understand the real cost and terms that may affect me during and after the lease, so I can make an informed decision before signing. Leases can be difficult to interpret, and a normal web search cannot analyze a specific contract. A basic summary may miss hidden fees, conflicting terms, or clauses that need clarification. RentGuard organizes key information and highlights unclear or potentially unfavorable terms with evidence, helping the renter know what questions to ask.

## Design

RentGuard is a single-page Streamlit application on Google Cloud Run. The user uploads one text-based PDF or TXT lease or selects a built-in example, then enters an address and concern. Files are processed in memory and are not stored after the session. The application also reads official tenant resources and dated NYC HPD building snapshots, but does not write to an external system.

The parser turns the lease into evidence chunks with page locations. A structured-output model extracts rent, term, deposit, fees, utilities, and clauses into a Pydantic schema. Missing information stays null, and conflicting values are preserved. A deterministic Decimal tool calculates monthly cost, non-refundable term cost, and move-in cash. Semantic RAG retrieves relevant lease clauses and official tenant guidance.

The system has two logical agents. The Investigator receives the lease profile, costs, building report, user concern, and evidence. It chooses focused lease retrieval, policy retrieval, or HPD tools, then produces findings with evidence IDs and questions needing confirmation. The Critic is a separate model call with different instructions. It checks each finding against the evidence and returns pass or revise, unsupported claims, and follow-up checks. The Investigator may revise once to limit latency and cost.

Before publication, deterministic guardrails confirm that evidence IDs exist, amounts match the cost tool, HPD totals match the snapshot, and tool limits were followed. Unsupported findings are removed or marked uncertain. The report displays costs, building history, conflicts, unknowns, sources, and an audit trail. Logs contain tool names, status, latency, and token usage, but not hidden reasoning or private lease text.

## Evaluation

We will evaluate RentGuard with a frozen offline suite of twelve cases. The inputs will include synthetic leases and addenda, a small official-policy corpus, and independently verified HPD snapshots. The cases cover lease extraction, exact cost calculation, semantic retrieval, complaint and violation counts, conflicting documents, invalid citations, prompt injection, and unavailable or partial data. Six cases will be used during development and six will be held out until the final comparison.

Each case contains expected fields and deterministic checks. We will compare exact rent and fee amounts, calculated totals, building status, evidence-ID validity, and required or prohibited claims. HPD expected counts will be calculated independently rather than by reusing the function under test. We will also manually check whether each factual statement is actually supported by its cited evidence. A case passes only when all required checks pass. On the six holdout cases, we will run the same model, tools, and snapshots with the Critic off and on, then compare task success, evidence validity, unsupported claims, latency, and token usage. We will report failures and degradation paths instead of removing them from the results.

## Token cost

A task may use lease extraction, several Investigator calls, one Critic review, and at most one revision. Retrieval also embeds document chunks and queries; precomputed policy embeddings are tracked separately. We record each call’s model, billed input and output tokens, and embedding tokens. Token cost is the sum of input tokens times input price and output tokens times output price, plus embedding tokens times their price, with rates quoted per million tokens. PDF parsing, HPD lookup, and Decimal calculations add no model tokens. In one completed run, [call count] calls used [token count] tokens and cost [$amount] at [provider/date] prices.

## Metrics

If RentGuard were used at scale, we would monitor successful report completion, p50 and p95 latency, model and tool error rates, partial-data responses, and cost per investigation. Quality metrics would include evidence-validation failures, unsupported claims blocked by guardrails, exact amount accuracy, and the percentage of reports revised by the Critic. We would also track which tools fail most often and whether users finish the investigation after receiving a result. Private lease text would not be included in analytics or logs.

## Risks
