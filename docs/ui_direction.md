# RentGuard UI Direction

This is a design note for the later product-polish phase. It does not authorize UI changes
before the real investigation workflow is connected and stable.

## Ownership

Andrew owns the product UI, with team review of the final visual direction and demo flow.

## Product character

RentGuard should feel like a careful renter's review desk, not a generic AI dashboard. The
interface should be calm, credible, specific to leases, and comfortable to read under time
pressure. It should make evidence and uncertainty feel more important than the model itself.

## Visual principles

- Establish a small, intentional visual system: chosen type scale, restrained color palette,
  spacing rhythm, borders, and status treatments.
- Avoid default-looking AI product conventions such as glowing gradients, chatbot-first layout,
  excessive rounded cards, decorative sparkles, and vague “AI insight” labels.
- Use renter-specific language and information hierarchy rather than generic analytics widgets.
- Lead with the decision: known cost, material clauses, conflicts, unknowns, and questions to ask.
- Keep evidence one action away and show page/source locators in a consistent citation style.
- Distinguish facts, warnings, conflicts, missing information, and model uncertainty visually
  without making legal or safety claims.
- Prefer a composed editorial layout over a wall of independent cards. Dense lease information
  should remain scannable and should not be hidden merely to make the screen look minimal.
- Use plain, human-written microcopy. Do not describe every section with generic assistant text.
- Maintain accessibility: readable contrast, keyboard navigation, descriptive labels, and a
  responsive layout that still works on a laptop during the class demo.

## Later design process

1. Collect a small reference set from tenant guides, contract-review tools, and editorial reports.
2. Choose a visual direction as a team before changing Streamlit styles.
3. Design the result hierarchy around the three grader tasks, starting with Hidden Fees.
4. Implement one polished vertical slice and review it with real content at normal laptop size.
5. Apply the approved system to Building Check, Evidence Conflict, loading, partial-data, and
   error states.
6. Run a final “generic AI look” review and remove elements that do not serve renter decisions.

