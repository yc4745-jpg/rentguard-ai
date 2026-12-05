# Document and cost module handoff

This is an implementation handoff, not the course-required `DESIGN.md`. The latter
must be written by the team without AI assistance.

## Delivered independently

- `parse_documents(files)` accepts binary TXT/PDF uploads or `DocumentFile` values.
  PDF pages and nonblank TXT lines become source-located `DocumentEvidence` records.
  The parser never sends document text to a model or writes it to disk.
- `calculate_cost(CostProfile)` handles exact money, duplicate mentions, conflicts,
  unknown amounts, refundable charges, and explicit move-in timing. It returns
  calculated amounts together with partial-result flags and supporting evidence IDs.
- `data/samples/` contains fictional input text; `evals/ruochen_costs.py` runs two
  frozen arithmetic cases without model credentials.

## Shared-contract adapter still needed

Andrew owns `rentguard/schemas.py` and its frozen JSON fixtures. That file was not
present on `main` when this branch began. `DocumentEvidence.as_dict()` uses the seven
`Evidence` fields listed in the team plan (`id`, `source_type`, `source_name`, `locator`,
`text`, `url`, `as_of`). Once the schema lands, validate each dictionary with
`Evidence.model_validate(...)` and align any differing field names in a small adapter.

The extraction adapter should convert the shared `LeaseProfile` into `CostProfile`
and `CostLine` values. The model must provide source evidence IDs for every charge;
the cost module calculates totals itself. The output adapter should map
`CalculatedCosts.as_dict()` to the shared `CostBreakdown` without dropping the partial
flags or unresolved lines. The unified eval runner can import `run_case()` from
`evals/ruochen_costs.py`.

## Decision record (2026-12-05)

The following are implementation decisions within Ruochen's owned modules. They are
already coded and tested, and can be revised in a small follow-up PR if the team has
a concrete counterexample:

| Area | Current rule | Why |
| --- | --- | --- |
| Document input | UTF-8 TXT or text-based PDF; no OCR | Matches the locked MVP and gives an explicit error for unsupported scans. |
| Evidence locator | One item per PDF page or nonblank TXT line | Every extracted amount can point back to a document and a human-readable location. |
| Money | `Decimal` cents; never accept a binary float or silently round | Prevents model arithmetic and cent-level drift. |
| Duplicate mention | Same category and normalized label with the same stated amount counts once; source IDs are combined | A lease and addendum may repeat one charge. |
| Conflicting amount or move-in timing | Do not count that charge; emit an unresolved record with all source IDs | A disputed charge must not become a confident total. |
| Missing amount | Keep it unresolved; never treat it as zero | A known subtotal is not the full obligation. |
| Refundable charge | Exclude it from nonrefundable term cost; include it in move-in cash only if explicitly due then | Deposit and expense are different quantities. |

These choices cross owner boundaries and need Andrew's agreement before the PR is
merged into the application. Ruochen can propose defaults and implement adapters,
but should not independently freeze another owner's schema, UI wording, or project
dependencies:

| Owner to confirm | Exact question | Current proposal |
| --- | --- | --- |
| Andrew — shared schema | What are the final fields and validators for `Evidence`, `LeaseProfile`, and `CostBreakdown`? | Validate parsed items through `Evidence.model_validate`; convert extracted charges to `CostProfile`; preserve partial flags and unresolved lines in the report. |
| Andrew — extraction | How are fee cadence, refundability, evidence IDs, and whether a charge is due at move-in represented? | Make move-in timing `true` / `false` / unknown rather than guessing. Unsupported or conflicting extraction stays unresolved. |
| Andrew — product wording | How should the three totals be labeled? | Call the move-in figure a **known minimum** when any charge or timing is unknown; never present a partial total as the entire lease cost. |
| Andrew — dependencies | Which PDF library and Python version are locked for deployment? | Add `pypdf` to `pyproject.toml` and `uv.lock`; this branch was exercised with pypdf 7.2.0. |
| Andrew — evaluation | What case schema does the unified runner require? | Import `evals.ruochen_costs.run_case` or convert its two frozen cases without changing their expected amounts. |
| Wenyu — guardrails | How will the publication gate verify cost claims? | Check displayed numbers against `CalculatedCosts`, retain supporting IDs, and suppress totals that are `null` or unresolved. |

## Current completion boundary

| README acceptance item | Status |
| --- | --- |
| Independent parser and cost modules, without model/HPD/Streamlit | Complete; 14 model-free unit tests pass. |
| Synthetic demo documents and two cost eval cases | Complete; both standalone cases pass. |
| Source-located PDF/TXT evidence and exact-cost conflict handling | Complete in local interfaces. |
| Shared-schema-valid JSON and full Example 1 integration | Pending Andrew's frozen schema and extraction adapter. |
| Runtime dependency in the deployable app | Pending Andrew's `pyproject.toml` and lockfile. |
| Course `DESIGN.md` contribution | Pending human authorship; this handoff must not be copied into it. |

## Cost formulas and limits to confirm with Andrew

1. Map `LeaseProfile` fee categories to `rent`, `recurring_fee`, `utility`,
   `one_time_fee`, and `refundable_charge` without guessing a category.
2. `known_nonrefundable_term_cost` currently equals known monthly charges times the
   stated term, plus known one-time nonrefundable charges. It excludes deposits.
   Unknown utilities and conflicting charges make this a partial known amount.
3. `known_move_in_cash` includes only charges explicitly marked due at move-in.
   An unknown due date is never assumed. Confirm whether the UI should call this
   a *known minimum* and which charges the sample lease says are due then.
4. The parser caps each file at 5 MB and each PDF at 50 pages, with up to four
   files in one call for built-in multi-document examples. The public upload UI
   can still limit a user to one file as the MVP requires.
5. Add `pypdf` to the runtime dependencies in Andrew's `pyproject.toml` and lockfile.

## Reproduce

With the runtime `pypdf` dependency installed:

```sh
python -m unittest discover -s tests -v
python -m evals.ruochen_costs
```

The cost eval command uses only Python's standard library. The document tests include
generated two-page PDF input and reject a PDF with no extractable text.
