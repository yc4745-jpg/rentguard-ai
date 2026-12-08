# RentGuard AI Design

## User story

As someone looking to rent a room or apartment in New York City, I want to understand the real cost and terms that may affect me during and after the lease, so I can make an informed decision before signing. A normal search cannot read my particular contract, and a short summary can miss extra fees or conflicting terms. RentGuard brings those details together and points me to the relevant source, so I know what to ask before committing.

## Design

The user uploads a searchable PDF or TXT lease, with up to three supporting files. The first file is treated as the lease and the others as addenda. The parser preserves filenames and page or line locations. Gemini extracts typed fields, including missing amounts and conflicts. Decimal code calculates supported costs; the model does not perform authoritative arithmetic.

Semantic RAG embeds document chunks and retrieves relevant evidence. Official policy material has a separate index. If the user supplies an NYC address, HPD lookup resolves the building and reads complaint and open-violation records. Matching dated snapshots can provide a fallback when the live source fails.

The Investigator chooses retrieval or housing tools within a four-call budget. A separate Critic checks its candidate findings and can request one revision. Deterministic guardrails reject unsupported citations, incorrect numbers, and mismatched building IDs before publication. These implement structured output, guardrails, Semantic RAG, Generator/Critic, and offline evaluation across four course groups.

Streamlit shows basic information, expandable concerns, building context, and a summary. Processing labels identify the active tools and agents. Follow-up chat uses one grounded Gemini call over the report and selected evidence. External records are read-only; the app writes session state and downloadable output, without modifying source documents. Samples load saved synthetic reports rather than rerunning the agents.

## Evaluation

Our frozen offline suite has twelve cases: eight synthetic and four official-public, split into six development and six holdout cases. All twelve passed. Deterministic checks cover document locations, exact costs, semantic retrieval, HPD counts, citations, partial data, and Critic revision. The saved Critic off/on comparison exercises one scripted wrong-amount correction; it does not measure live Gemini quality across six cases.

A separate frozen live holdout used four new synthetic leases with the Critic enabled. Three cases and 32/33 checks passed. Extraction omitted an electricity obligation without a stated amount. After fixing the omission and timeout handling, the same cases passed 4/4 and 33/33 checks. We report that rerun as regression testing, not a fresh holdout.

Four unmodified government lease forms passed 40/40 frozen checks, although two Critic calls timed out. A later two-case HUD regression initially exposed failed extraction. After recovery changes, both cases passed all 22 checks through the full extraction, RAG, Investigator, and Critic path in about 51–56 seconds. Saved reports retain the earlier failures. Blank fields in these public forms test uncertainty handling rather than real-user accuracy.

A December 7 expansion ran four new NY public forms and a three-file bundle online. All 45 frozen unknown-field checks passed, and the bundle preserved every source. Additional review found fee caps/per-unit charges displayed as definite fees, reassuring summaries despite missing basic information, one agent fallback, and no bundle clarification questions. These failures were outside the frozen score and remain open. The numeric two-file task still needs acceptance. We check retrieval evidence/order but have not reported precision@k or recall@k.

## Token cost

One recorded Cloud Run task on December 6, 2026 used Gemini 3.8 Flash for generation and Gemini Embedding 001 for embeddings: 6,792 input, 1,192 output, and 194 embedding tokens. Using the historical run's rates of $0.75 per million input and $3.75 per million output tokens gives $0.009564 for generation. This is an estimate, not the complete bill: thinking/cache accounting and embedding billing units were not fully reconciled. Cloud Run and follow-up calls are separate. Longer files, tool iterations, and a revision increase usage. We preserve the measured tokens and estimate limitations rather than claiming every review costs one cent.

## Metrics

We would track report completion, partial reports, p50/p95 latency, model/tool failures, and cost per review. Quality measures include exact amount accuracy, citation validity, unsupported claims blocked, and Critic revision frequency. We would separately monitor extraction recovery and HPD source availability, since a completed partial report is different from a complete analysis. Product measures include whether users open concerns, inspect sources, and ask follow-up questions. Private lease text would be excluded from analytics.

## Risks

The main risk is confusing missing information with reassuring information. An unavailable HPD field must remain Unknown, and complaints must not become confirmed violations. Tests cover missing, partial, mismatched, and zero-count records. Live public data can still fail or change.

Long documents also caused extraction and Critic timeouts. Recovery now preserves supported facts and clearly marks skipped analysis; the latest targeted HUD rerun passed, but it is only two examples. The Critic did not prevent every extraction omission, so deterministic validation and explicit unknowns remain necessary. Follow-up answers can misinterpret evidence, and our rule-based attention summary is not a calibrated risk score. Scanned files remain unsupported without OCR. Before submission, we still need the final browser acceptance run and teammate review.
