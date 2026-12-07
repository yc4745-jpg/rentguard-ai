# Saved evaluation results

`holdout_critic_off.json` and `holdout_critic_on.json` are deterministic offline
reports produced on 2026-12-06. All six holdout cases passed in both configurations.

Only `critic_wrong_amount_revision` exercises the Critic toggle: without the Critic,
the wrong amount is blocked and no finding is published; with the Critic, one bounded
revision produces the supported amount. The other five holdout cases are deterministic
cost or HPD checks and do not call a model.

These reports demonstrate orchestration and fail-closed behavior. They do not measure
live Gemini quality, statistical significance, or a six-case model comparison. Any
future live-model report must record the model ID, prompt version, snapshot versions,
token usage, and run date separately.

`prelaunch_hud_regression_2026-12-06/` is a targeted live regression of two public
HUD model leases after the move-in cash and Critic-timeout fixes. It intentionally
preserves a failed extraction case; see `docs/prelaunch_hud_regression_2026-12-06.md`
for the launch decision.

`post_fallback_regression_2026-12-06/` is the clean live rerun on deployed commit
`715f6b8`: both HUD cases and all 22 frozen checks passed. See
`docs/post_fallback_regression_2026-12-06.md` for the final controlled-demo decision.
