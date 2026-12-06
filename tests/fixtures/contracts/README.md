# Contract fixtures

These files are synthetic interface fixtures, not model outputs or government records. They allow document, housing, agent, UI, and eval work to proceed independently while sharing strict Pydantic contracts.

- `final_report_hidden_fees.json`: deterministic cost acceptance example.
- `final_report_building_check.json`: synthetic HPD-shaped data; must be replaced before the real demo.
- `final_report_evidence_conflict.json`: cross-document conflict and prompt-injection example.
- `critic_response.json`: the Critic output contract.
