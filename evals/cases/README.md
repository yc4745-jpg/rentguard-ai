# Eval cases

The suite contains twelve frozen cases:

- six `development` cases that may be used while debugging;
- six `holdout` cases that must not be used to tune prompts after results are seen;
- eight synthetic cases with controlled expected answers;
- four official-public cases: one dated NYC tenant-rights retrieval corpus and
  three dated NYC Open Data HPD snapshots.

Every JSON case records its task, split, data kind, provenance, input, and expected
deterministic output. Public counts describe a frozen snapshot, not current building
conditions or a safety assessment.

Run all cases:

```sh
uv run python -m evals.runner
```

Run only the holdout split with the deterministic Critic pattern disabled or
enabled:

```sh
uv run python -m evals.runner --split holdout --critic off
uv run python -m evals.runner --split holdout --critic on
```

The current Critic comparison is a deterministic orchestration check. A live Gemini
quality comparison must be reported separately and must not be confused with this
offline pattern test.

The separate `real_world_cases.json` suite contains five unmodified public-agency
lease forms. Validate their frozen hashes and parser behavior with:

```sh
uv run python -m evals.validate_real_world
```

It is a public-form robustness suite, not a representative sample of executed leases.
