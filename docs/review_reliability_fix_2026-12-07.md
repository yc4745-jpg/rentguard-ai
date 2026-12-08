# Review coverage, questions, and service recovery — December 7, 2026

## Behavior

Missing facts now generate bounded follow-up questions on successful agent runs as well as degraded runs. Rent, deposit, and term are checked directly, so an omitted `unknown_fields` entry cannot suppress the question. Required questions come first, followed by distinct model questions, up to ten total. This is a deterministic coverage guarantee, not a claim that every question is model-generated.

The overall assessment now separates coverage from attention. Missing monthly rent or term takes priority and shows **Insufficient information**. A failed/skipped extraction, index, or agent review shows **Review incomplete** when those core fields are available. Otherwise, conflicting fields or two or more flagged clauses show **Resolve key issues**; unresolved costs or one flagged clause show **Clarify specific terms**; remaining cases show **No major flags found**. Clause flags use the existing keyword rules, not a calibrated probability or legal fairness judgment. Each label has its meaning and next action inline; an expander explains all five. Optional HPD absence alone does not imply an incomplete lease review.

Non-timeout extraction failures now enter the same quick/local recovery path as timeouts. Semantic indexing has a 30-second deadline and returns a disclosed partial report if it fails. Failed agent tools mark the report partial even if the agent subsequently finishes. Available extracted clauses and supported costs are retained.

The Investigator/Critic JSON adapter allows at most two attempts total for empty or syntactically invalid/non-object JSON, or transient provider status 429/500/502/503/504. Other provider errors fail immediately. The existing overall agent deadline still applies. Safe audit metadata distinguishes role, failure category, and available numeric provider status without including private provider messages. These changes do not establish the cause of the earlier recorded RuntimeError, and cannot guarantee provider availability or full review completion.

## Validation

All **155 automated tests passed** without live model calls. Regressions cover successful-agent missing questions, the saved three-file bundle with missing unknown-field annotations, saved flood/consent/bundle assessment labels, all three attention labels, incomplete-review precedence, malformed/empty JSON, retry limits and permanent errors, failed extraction, index errors/deadlines, and safe Critic error reporting. Original evaluation artifacts are unchanged.

A model-free Streamlit AppTest rendered the sample report without exceptions and verified the new assessment label and explanation expander. No fresh live Gemini evaluation was run; this is behavior/recovery validation, not a new model-quality result.
