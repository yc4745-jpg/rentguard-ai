# Wenyu integration notes (implementation handoff)

The independent core originated on `wenyu/housing-agent`. It is integrated only
after shared interfaces and deterministic behavior are verified.

- Housing: `load_building_snapshot(id)` and `resolve_preset_address(address)` return
  the internal `HousingSummary`. `load_building_report(id)` adapts a verified
  snapshot to the shared `BuildingReport` plus linked `Evidence` without replacing
  unknown values with zero. `load_live_building_report(address)` now resolves an
  exact NYC address through the official Buildings dataset, then queries the
  official Complaints and Violations datasets. Independent source failures preserve
  verified results from the other sources and leave unavailable values as `None`.
- Investigator: investigate_core accepts separate async model and critic_model callables (instructions, JSON context), async read-only retrieve/housing tools, authoritative costs/housing, evidence list, and trusted claim_sources keyed by (kind, field). Return model JSON, not prose.
- Claim bindings must originate in trusted computation/extraction adapters, not model output or arbitrary retrieved text. Map evidence IDs to the actual supporting fields. Missing bindings suppress numeric findings.
- Critic: one review, at most one revision, no revision tool calls. Fake model tests do not demonstrate actual model quality.
- Production integration: a complete address in the Streamlit upload flow selects
  live mode. Network failure falls back only to an exact verified local snapshot;
  an unknown address remains unavailable while lease analysis continues.
- Frozen snapshots: 421713, 510711, 510865; collected 2026-12-05. Counts represent
  the query window/snapshot, not a current safety assessment. A read-only official
  API check on 2026-12-06 confirmed building 421713's address, 63 open violations,
  and 36 open Class C violations. The same frozen complaint window then returned
  5,111 distinct complaint IDs rather than the snapshot's 5,081, consistent with
  later backfills to the live dataset. The product displays live values with the
  query date and keeps the dated snapshots only as a clearly labeled fallback.
- Commands: python -m unittest discover -s tests -p 'test_housing.py' -v ; python -m unittest discover -s tests -p 'test_investigation_core.py' -v ; python -m evals.wenyu_housing.
- The team owns the ideas and final decisions in `DESIGN.md`; AI assistance may be
  used under the course's updated policy.
