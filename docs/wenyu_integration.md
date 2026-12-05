# Wenyu integration notes (implementation handoff, not DESIGN.md)

Independent core is on wenyu/housing-agent; Draft PR #1. Do not merge until shared interfaces and real model behavior are verified.

- Housing: load_building_snapshot(id) and resolve_preset_address(address) currently return HousingSummary. Adapt to the agreed BuildingReport without silently replacing None with zero.
- Investigator: investigate_core accepts separate async model and critic_model callables (instructions, JSON context), async read-only retrieve/housing tools, authoritative costs/housing, evidence list, and trusted claim_sources keyed by (kind, field). Return model JSON, not prose.
- Claim bindings must originate in trusted computation/extraction adapters, not model output or arbitrary retrieved text. Map evidence IDs to the actual supporting fields. Missing bindings suppress numeric findings.
- Critic: one review, at most one revision, no revision tool calls. Fake model tests do not demonstrate actual model quality.
- Known remaining integration work: shared schema adapter, conflict findings and source-supported questions, real model provider, token/latency accounting, unified eval runner, Cloud Run end-to-end demo.
- Frozen snapshots: 421713, 510711, 510865; collected 2026-12-05. Counts represent the query window/snapshot, not a current safety assessment. High complaint count for 421713 merits independent source reconciliation.
- Commands: python -m unittest discover -s tests -p 'test_housing.py' -v ; python -m unittest discover -s tests -p 'test_investigation_core.py' -v ; python -m evals.wenyu_housing.
- Keep DESIGN.md handwritten as required by the course.
