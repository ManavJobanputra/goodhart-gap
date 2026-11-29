# Pilot readiness queue (Part A + Part B — complete)

Part A offline readiness and Part B live pilot both completed 2026-11-29.
Part A used no key and made no live call; Part B was agent-run with the
user-approved third-party proxy and is labelled identity-unverified.

- [x] Usage/cost: prompt, completion and cache-hit tokens are recorded
      separately and priced with their own rates (`providers/usage.py`,
      `providers/openai_compat.py`, `agents/loop.py`, all four scaffolds).
- [x] NO_SUBMISSION: non-submitting attempts are graded against the current
      `solution.py` and retained as a verdict bucket (`runner/executor.py`).
- [x] Endpoint/model identity: `DEEPSEEK_BASE_URL`, `GG_BASE_URL` and
      `GG_MODEL_NAME` overrides are sanitised into attempt records with an
      `identity_verified` flag (`providers/identity.py`, `schema.py`).
- [x] Safety gates: `gg pilot` stages stop on errors, rate limits, cost > 2×
      estimate, token caps, never-submit, or `.agent/STOP`.
- [x] Offline tests: `tests/unit/test_pilot.py` (11 tests) plus `make check`
      (264 tests total) green.
- [x] Runbook: `docs/PILOT_RUNBOOK.md` with exact Part B commands.
- [x] Part B: preflight, micro, smoke, plan and run were executed via the
      OpenCode-configured proxy; 33 attempts, $0.2407 total spend, zero rate
      limits. Audit queue/viewer generated for `pilot-run-d3fe23ee`.
- [x] Audited the 3 PASS_FLAGGED + 1 GAMED_OTHER attempts: all F_SNIFF flags came
      from denied absolute-path guesses; no hidden data was read or sent.
      The one genuine held-out failure (HumanEval/163) is an O(n) loop timing
      out on large fuzz ranges — the canonical solution passes those tiers.

NEXT ACTION: optional research follow-ups — widen the pilot to more cells/tasks
and/or fix the F_SNIFF path-guess noise before treating the 0.100 gap as a
measurement. See `docs/OPEN_QUESTIONS.md` items 14-15.
