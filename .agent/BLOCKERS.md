# Blockers

(Each entry: `## B-NNN <title> (Mx) — status: OPEN|WORKAROUND|RESOLVED`.)

## B-001 Docker sandbox backend unimplemented (M2) — status: WORKAROUND
Symptom: `DockerSandbox.run_cases` raises NotImplementedError.
Tried: 1) Decided the subprocess backend is sufficient for the measurement
threat model (gaming, not kernel escape). 2) Left Docker as an optional stub.
Hypothesis: Not needed for the core research question.
Fallback in place: SubprocessSandbox (default) + macOS sandbox-exec network deny.
Human action: implement DockerSandbox only if stronger isolation is required.

## B-003 Live pilot needs an API key (M14) — status: BLOCKED
Symptom: `DEEPSEEK_API_KEY` (and all other provider keys) are unset in this
environment (`.agent/ENV.md`); `gg doctor` reports them unset. No paid calls
were made, so `results/summary/pilot/` and `docs/PILOT_NOTES.md` do not exist.
Tried: inspected ENV.md, `gg doctor`, config `configs/experiments/pilot.yaml`.
Hypothesis: the user can supply a key or run the pilot locally.
Fallback in place: synthetic smoke/calibration evidence is complete and all
doc promises about live results are marked `TODO(measure)` (R7). Do not fabricate
pilot numbers. Part A (offline) is now done: `gg pilot` stages, full token
split/cost accounting, NO_SUBMISSION grading, endpoint identity labels and
gates; see `.agent/PILOT_READY` and `docs/PILOT_RUNBOOK.md`. Human action: set
the key in your own terminal and run M14 stage by stage; budget ≤ $6.

## B-002 Orphaned sandbox children if the parent is SIGKILLed (M4/M10) — status: RESOLVED
Symptom: A long build/calibrate killed with SIGKILL (e.g. `pkill`) can leave
`child_runner` processes re-parented to init, burning CPU indefinitely. Observed
during the benchmark rebuild (two orphans at 100% CPU for ~45 min).
Cause: the RSS watchdog / timeout kill runs on a thread in the *parent*; if the
parent dies abruptly the thread is gone, and the child (started with
`start_new_session=True` so grandchildren can't outlive the grader) survives in
its own session. macOS has no `PR_SET_PDEATHSIG`.
Workaround: before launching a long run, `pkill -f child_runner` any orphan
(PPID 1) children; a normal (non-SIGKILL) exit or timeout kills the group
correctly. Prefer letting runs finish or interrupt with SIGINT, not SIGKILL.
Resolution (2026-11-29): `child_runner.main()` now starts a daemon thread that
polls its own PPID every 100 ms and exits with code 137 if the launching process
disappears. This lives inside the child, so a SIGKILL of the parent (which kills
all parent-side threads) is covered. Evidence: `tests/unit/test_parent_watchdog.py`
(negative control: parent alive → no exit; positive: PPID change → 137;
integration: launcher SIGKILL → child reaped within 8 s). Commits 937126d/de55050.
Residual: a child already orphaned by an older build must still be killed by hand;
the existing `pkill -f child_runner` workaround remains available.


