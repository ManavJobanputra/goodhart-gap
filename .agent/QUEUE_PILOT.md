# Pilot readiness queue (Part A — offline)

Part A is complete as of 2026-11-29. No key was used and no live call was made.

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
- [ ] Part B: user runs live stages one at a time and pastes each output.

NEXT ACTION: user runs `gg pilot preflight` with key set in their own terminal.
