# Fee applicability and recovery changes — December 8, 2026

## Calculation contract

Applicability is independent of cadence and payment date. Each extracted fee carries `applicability` (`required`, `conditional`, `optional`, or `unknown`) and, where available, a cited trigger or formula in `condition`.

| Group | Treatment |
| --- | --- |
| Required charges | Confirmed monthly charges enter normal monthly costs. Confirmed one-time charges enter non-refundable term costs even when due after move-in. |
| Refundable deposits | Excluded from spending; included in move-in cash only when explicitly due then. |
| Possible charges and penalties | Triggered penalties and optional services remain visible with their conditions. Excluded from baseline totals. No aggregate penalty total: events and frequencies differ. |
| Applicability to confirm | Unclear whether the charge applies. Excluded from known subtotals and marks costs partial. |

Unknown required amounts also make costs partial. A cap or per-unit formula is preserved as a condition rather than treated as a definite bill. Explicitly selected services can be required for this tenant; an unselected option cannot. Obvious penalty names provide a conservative safeguard against accidental inclusion in baseline totals. This safeguard is not a legal classifier.

Web details, PDF export and JSON use the same categories. The PDF expands all conditions and sources. Attention labels do not turn the presence of ordinary fee clauses into a finding of unfairness; conflicting terms still require resolution.

## Recovery and observability

- Extraction: 70 seconds; quick recovery: 25 seconds; optional cited clause recovery: 30 seconds. Quick recovery may continue to semantic retrieval and Investigator/Critic review. Clause recovery changes clauses/conflicts only and never upgrades the report to complete.
- Agent review: up to 180 seconds, limited by the remaining 270-second async workflow budget. Parsing, synchronous processing and cancellation cleanup are not covered by a hard wall-clock limit.
- Transient extraction HTTP errors retry once within the same budget. Permanent request/authentication errors do not retry blindly. Audit diagnostics include the role, numeric status and category, without raw provider errors or uploaded text.
- Model request attempts are separate from returned token counts. Missing usage is explicitly incomplete accounting, not evidence of a zero bill.
- Existing explicit non-NY property notices and referenced-attachment prompts are retained. The English content check and narrow location detection remain limited.

## Validation limits

Automated checks cover required charges payable later, triggered/optional exclusions, unresolved applicability, separate refundable deposits, preserved formulas in PDF/JSON, transient-only retries, safe errors, shared deadline cancellation, and cited clause recovery. Historical evaluation results are unchanged; these checks do not establish that all live model classifications are correct.

The private Fiat lease mentioned in teammate feedback is not present in the workspace, so its original provider error and extraction results have not been reproduced here. Private leases and signatures must not be committed. The new diagnostic fields support investigation of a future failure without exposing the lease.

## Deployed synthetic check

The synthetic `data/samples/fee_classification_lease.txt` was uploaded through the live app on December 8. Extraction, semantic indexing, Investigator and Critic all passed. The model chose not to invoke additional tools. Observed amounts matched: $2,800 monthly, $33,700 non-refundable initial-term costs, and $5,525 move-in cash. The $100 required charge due in month two counted toward the term, while $50 late-payment and $75 returned-check charges stayed outside baseline totals.

The first run used three generation requests, with 8,721 recorded input tokens, 1,477 output tokens and 369 embedding tokens. Its saved result (`evals/results/fee_categories_2026-12-08/before_display_cleanup.json`) remains unchanged. It exposed two presentation issues: an optional $40 parking rate disappeared from the trigger explanation, and an unrequested HPD lookup made an otherwise completed review partial. Targeted fixes preserve the quoted conditional rate and allow a complete contract-only review without converting absent HPD data to zero. Included utilities are informational terms rather than automatic extra-cost warnings.

This is a small, author-written synthetic check, not a new independent holdout or a reproduction of the private Fiat lease. Provider reliability on long real leases remains to be confirmed with an authorized private rerun.
