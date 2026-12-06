# Document and cost module handoff

This is an implementation handoff, not the course-required `DESIGN.md`. The team
owns the project ideas and final design decisions; AI assistance may be used under
the course's updated policy.

## Delivered independently

- `parse_documents(files)` accepts binary TXT/PDF uploads or `DocumentFile` values.
  PDF pages and nonblank TXT lines become source-located `DocumentEvidence` records.
  The parser never sends document text to a model or writes it to disk.
- `calculate_cost(CostProfile)` handles exact money, duplicate mentions, conflicts,
  unknown amounts, refundable charges, and explicit move-in timing. It returns
  calculated amounts together with partial-result flags and supporting evidence IDs.
- `data/samples/` contains fictional input text, including a variable-rent edge
  case; `evals/ruochen_costs.py` runs two frozen arithmetic cases without model
  credentials.

## Shared-contract adapter still needed

Andrew merged `rentguard/schemas.py` and its frozen JSON fixtures in PR #3.
`parse_documents()` now returns validated shared `Evidence` objects with the seven
contract fields (`id`, `source_type`, `source_name`, `locator`, `text`, `url`,
`as_of`). Uploaded private files are explicitly typed as lease, listing, or
addendum; other source types are rejected.

The extraction adapter should convert the shared `LeaseProfile` into `CostProfile`
and `CostLine` values. The model must provide source evidence IDs for every charge;
the cost module calculates totals itself. `to_cost_breakdown()` now maps a
calculated result into the shared `CostBreakdown` when its required numeric totals
are known. It refuses to turn unknown monthly or move-in values into zero. The
unified eval runner can import `run_case()` from `evals/ruochen_costs.py`.

**Contract blocker after PR #3:** `LeaseProfile` and `FeeItem` do not carry
`due_at_move_in`, source IDs for rent/deposit as distinct charges, or a verified
`fixed_monthly_throughout_term` flag. The application therefore cannot safely
construct `CostProfile` from model extraction yet. `CostBreakdown` also requires
non-null numeric monthly and move-in totals and has no per-total partial flags.
The converter works for supported known-subtotal cases but raises when the
contract cannot represent an unknown figure. Andrew should add backward-compatible
extraction fields and agree how the report/UI will represent unavailable totals
before the vertical slice is called complete.

## Decision record (2026-12-05)

The following are implementation decisions within Ruochen's owned modules. They are
already coded and tested, and can be revised in a small follow-up PR if the team has
a concrete counterexample:

| Area | Current rule | Why |
| --- | --- | --- |
| Document input | UTF-8 TXT or text-based PDF; no OCR; reject any PDF page without extractable text | A silent skipped page might contain the very fee or clause the renter needs to see. |
| Evidence locator | One item per PDF page or nonblank TXT line | Every extracted amount can point back to a document and a human-readable location. |
| Money | `Decimal` cents; never accept a binary float or silently round | Prevents model arithmetic and cent-level drift. |
| Duplicate mention | Same category and normalized label with the same stated amount counts once; source IDs are combined | A lease and addendum may repeat one charge. |
| Conflicting amount or move-in timing | Do not count that charge; emit an unresolved record with all source IDs | A disputed charge must not become a confident total. |
| Missing amount | Keep it unresolved; never treat it as zero | A known subtotal is not the full obligation. |
| Refundable charge | Exclude it from nonrefundable term cost; include it in move-in cash only if explicitly due then | Deposit and expense are different quantities. |
| Term total | Calculate monthly charges times the term only when the complete monthly schedule is explicitly verified as fixed | A free month, stepped rent, or other concession makes simple multiplication misleading. |

These choices cross owner boundaries and need Andrew's agreement before the PR is
merged into the application. Ruochen can propose defaults and implement adapters,
but should not independently freeze another owner's schema, UI wording, or project
dependencies:

| Owner to confirm | Exact question | Current proposal |
| --- | --- | --- |
| Andrew — shared schema | How should `LeaseProfile` carry due-at-move-in timing, charge-specific source IDs, and verified fixed monthly schedule? How should `CostBreakdown` represent unknown monthly or move-in totals and partial flags? | Add compatible fields and avoid replacing unknown with zero; current converter refuses unrepresentable cases. |
| Andrew — extraction | How are fee cadence, refundability, evidence IDs, and whether a charge is due at move-in represented? | Make move-in timing `true` / `false` / unknown rather than guessing. Unsupported or conflicting extraction stays unresolved. |
| Andrew — extraction | How will concessions, free months, stepped rent, and net-effective advertisements be detected? | Set `fixed_monthly_throughout_term=true` only when the complete lease evidence supports a fixed schedule; otherwise leave the term total unavailable. `data/samples/concession_lease.txt` is a regression example. |
| Andrew — product wording | How should the three totals be labeled? | Call the move-in figure a **known minimum** when any charge or timing is unknown; never present a partial total as the entire lease cost. |
| Andrew — dependencies | Confirm the updated lockfile for deployment. | This branch now adds `pypdf` to `pyproject.toml` and `uv.lock`; the previously tested public PDF used pypdf 7.2.0. |
| Andrew — evaluation | What case schema does the unified runner require? | Import `evals.ruochen_costs.run_case` or convert its two frozen cases without changing their expected amounts. |
| Wenyu — guardrails | How will the publication gate verify cost claims? | Check displayed numbers against `CalculatedCosts`, retain supporting IDs, and suppress totals that are `null` or unresolved. |

## Current completion boundary

For the team's newly assigned `Token cost` section, see
[`ruochen_token_cost_workpad.md`](ruochen_token_cost_workpad.md). It records the
model-call inventory, calculation, and fields needed for one real run. The
team still owns the submitted `DESIGN.md`, and no actual per-task USD cost can be
claimed until Andrew's model adapters expose usage for a live run.

| README acceptance item | Status |
| --- | --- |
| Independent parser and cost modules, without model/HPD/Streamlit | Complete; shared Evidence output and CostBreakdown conversion now tested. |
| Synthetic demo documents and two cost eval cases | Complete; both standalone cases pass. |
| Source-located PDF/TXT evidence and exact-cost conflict handling | Complete in local interfaces. |
| Shared-schema-valid outputs | Evidence works; CostBreakdown works when the contract can represent the result. |
| Full Example 1 integration | Pending extraction mapping, payment timing, fixed-schedule evidence, and app adapter. |
| Runtime dependency in the deployable app | `pypdf` added to the manifest and lockfile on this branch; deployment unverified. |
| Course `DESIGN.md` contribution | This handoff is implementation evidence; the team should rewrite any reused material in its own project voice. |

## Cost formulas and limits to confirm with Andrew

1. Map `LeaseProfile` fee categories to `rent`, `recurring_fee`, `utility`,
   `one_time_fee`, and `refundable_charge` without guessing a category.
2. `known_nonrefundable_term_cost` currently equals known monthly charges times the
   stated term, plus known one-time nonrefundable charges, **only if** the complete
   monthly schedule is verified as fixed. It excludes deposits. If the schedule is
   unverified or variable, the term total is `null` with an explicit reason.
   Unknown utilities and conflicting charges make a computed figure partial.
3. `known_move_in_cash` includes only charges explicitly marked due at move-in.
   An unknown due date is never assumed. Confirm whether the UI should call this
   a *known minimum* and which charges the sample lease says are due then.
4. The parser caps each file at 20 MB and each PDF at 50 pages, with up to four
   files in one call for built-in multi-document examples. The public upload UI
   can still limit a user to one file as the MVP requires.
5. Keep `pypdf` in the runtime dependencies and lockfile after merging this branch.

## Real-world source checks for the team's policy and housing work

Our fictional pet onboarding charge is a *stated* charge, not a conclusion that it
is legally permissible. The cost module records what a document says; the separate
policy research and final report must distinguish that from any legal assessment.
The [NYC Tenant Bill of Rights](https://www.nyc.gov/site/hpd/services-and-information/tenant-bill-of-rights.page)
states an application-fee limit and a security-deposit limit. The earlier synthetic
sample used a $100 application fee; it was changed because that could distract from
the intended fee-arithmetic demonstration and imply normality. If the team wants a
policy-conflict case, it should cite and date the official source explicitly.

For the HPD side, the [HPD code-enforcement explanation](https://www.nyc.gov/site/hpd/services-and-information/code-enforcement.page)
describes inspections and violations issued where warranted after complaints. A
complaint count must therefore remain separate from a confirmed violation count.

## Product usefulness checks for integration

- The central conflict story involves a listing, lease, and addendum. The parser can
  accept up to four files, but the current public-upload plan allows only one. If
  there is room after the three grader examples work, the UI should accept optional
  listing/addendum files so a real renter can use this feature rather than only
  watching a preset. Preserve each file's source name and evidence IDs.
- HPD snapshots cover only three buildings. For any other address, the report should
  still complete lease-cost analysis and say building data is unavailable. It must
  never turn an unavailable lookup into "zero complaints" or a safety claim.
- [Wenyu's draft snapshot](https://github.com/yc4745-jpg/rentguard-ai/blob/wenyu/housing-agent/data/snapshots/hpd_421713.json)
  for Building ID `421713` contains 5,081 distinct complaint
  IDs in its stated 2024-12-05 to 2026-12-05 window. This is an unusually large
  count, and her integration note already calls for independent source
  reconciliation. Keep that check open before using the building as a headline
  demo; show the collection date and two-year window even after verification.
- Show the date of each official policy or HPD snapshot near its finding. A stated
  fee is not automatically a lawful fee; cost arithmetic and policy interpretation
  are separate steps.
- A free month, stepped rent, or advertised net-effective rate must not be treated
  as a fixed monthly payment. The optional `concession_lease.txt` sample checks
  this failure mode without expanding the locked grader demo scope.
- The current duplicate rule assumes identical category and label refer to one
  obligation. A per-pet or per-person fee can have multiple genuine instances.
  Extraction should distinguish the instances explicitly or mark the quantity
  unresolved; the UI must not imply that the current calculator handles every
  quantity-based fee automatically.
- PDF text extraction can still miss text embedded as an image on an otherwise
  readable page. Rejecting entirely unreadable pages prevents the clearest silent
  omission, but the UI should describe its analysis as based on *extracted text*
  and retain a path back to the original document for human review.

## Reproduce

With the runtime `pypdf` dependency installed:

```sh
python -m unittest discover -s tests -v
python -m evals.ruochen_costs
```

The cost eval command uses only Python's standard library. The document tests include
generated two-page PDF input and reject a PDF with no extractable text.
The two cost cases check arithmetic; they do not demonstrate model extraction or
end-to-end evidence binding, which remain integration work.

For a public-document smoke check, the parser also read the [NYC Tenant Bill of
Rights PDF](https://www.nyc.gov/assets/hpd/downloads/pdfs/services/tenant-bill-rights-english.pdf)
with pypdf 7.2.0: 2 source-located pages and 3,353 extracted characters from a
4,480,664-byte file. This is a real text-PDF parsing check, not a lease-extraction
or cost-calculation result. The PDF is not committed to this repository. Its size
is why the original 5 MB cap was raised to 20 MB.
