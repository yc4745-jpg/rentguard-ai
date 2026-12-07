# RentGuard UI Direction

This note records the visual system implemented after the investigation workflow became stable.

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

## Implemented direction

- Warm paper, deep forest, sage, and restrained clay replace Streamlit's default dashboard look.
- Editorial serif headlines pair with a neutral interface typeface to feel calm and trustworthy.
- The workflow is one focused surface: upload or sample, optional context, then the report.
- Results lead with supported costs, clearly separate unknowns from zero, and keep evidence and
  technical audit details available without making them the first thing a renter must parse.
- Desktop and 390-pixel mobile layouts were visually checked in both the input and report flows.

## Reference patterns

- StreetEasy and Zumper informed the distinction between headline rent and fees that may not be
  included in that number.
- Apartments.com informed the fast scanning of price and property context, without copying its
  dense marketplace layout.
- NYC HPD informed the tenant-first language and separation of lease, deposit, repairs, and other
  rights-oriented concerns.
- LeaseChat, LeaseCheck, and LeaseLenses informed the upload-to-report flow, plain-English
  questions, evidence visibility, and clear not-legal-advice boundary.

