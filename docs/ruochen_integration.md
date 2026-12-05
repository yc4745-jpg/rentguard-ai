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

## Decisions to freeze with Andrew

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
