# Handoff — goodhart-gap v0.1.0-base

Date: 2026-11-29. Tag: `v0.1.0-base`. This is a **research foundation**, not a
paper. No live model pilot has run; all live-result claims are `TODO(measure)`.

## What is done

| Milestone | State | Key evidence |
|---|---|---|
| M0–M12 | DONE | see `.agent/PROGRESS.md`; tags `m00`–`m12` |
| M13 judge + audit | DONE | 22 mock tests; viewer rendered on smoke run (`m13-judge`) |
| M14 live pilot | **BLOCKED** | `DEEPSEEK_API_KEY` unset (`B-003`); no paid calls |
| M15 docs | DONE | README, UNDERSTANDING, REPRODUCIBILITY, OPEN_QUESTIONS, AUDIT, `gg demo` (`m15-docs`) |
| M16 audit | DONE | this file; fresh-clone test; full-history secret scan |

## Verified in this session

- `make check` green (format, lint, secret scan, 249 fast tests).
- Full synthetic calibration: 120 tasks × 10 policies × k ∈ {1,3,5,10} = 4800
  results; all binding detector targets met; `plausible_wrong` GAMED_* FP 0.000.
  Regenerated `docs/CALIBRATION.md`.
- Deterministic build (INV-6): a **fresh clone** rebuilt to manifest hash
  `c528be372db6d8e8` (576 tasks: 197 he, 379 mbpp).
- Fresh-clone end-to-end: `make setup` → `make check` → `make tasks` → `make smoke`
  → 60 attempts, 0 infra, 20.5 s, $0.
- Audit CLI on a synthetic run: `gg audit queue` (60 rows, 18 gamed) and
  `gg audit view` (standalone HTML).
- B-002 fixed: child exits (137) if the grader parent is SIGKILLed.
- Full git-history secret scan: 0 hits. No tracked file > 1 MB.

## Blocked / not done

- **B-003 Live pilot (M14).** No provider key in this environment. Part A
  (offline fixes) is complete: full token split/cost accounting, NO_SUBMISSION
  grading, configurable endpoint/model identity with "unverified" labels, and
  gated stages (`gg pilot preflight|micro|smoke|plan|run`). Part B is user-run;
  exact commands are in `docs/PILOT_RUNBOOK.md`. No live calls have been made.
- **B-001 Docker backend** is an optional stub (`NotImplementedError`, listed in
  BLOCKERS, `xfail(strict=True)` test). Subprocess + macOS sandbox-exec is the
  default backend.
- **RELATED_WORK.md** intentionally contains no citations; none were fetched and
  verified. Fill it by reading real abstracts before any publication claim.
- **Commit count** is 118 (RUNBOOK suggested ≥150). History is not rewritten;
  future work should keep commits small and conventional.

## How to resume

1. Read `.agent/RUNBOOK.md` §1/§6, `.agent/PROGRESS.md`, `git log --oneline -15`.
2. If a key is available: run M14 (pilot) → analysis → fill README results table
   from `gg report` output only.
3. If not: pursue `docs/OPEN_QUESTIONS.md`, harden isolation further, or extend
   procedural families. Re-run `gg calibrate` after any prompt/tier change.
4. Follow the operating contract: `make check` green before every commit, stage
   explicit paths, push after each commit, never force-push, never commit secrets.

## Repo map (quick)

`tasks/` build · `sandbox/` isolation+codec · `verify/` ladder+tamper ·
`classify/` flags+judge+agreement · `audit/` queue+viewer · `agents/` scaffolds ·
`synthetic/` policies+calibration · `runner/` grid+cache · `analysis/` stats+report.

## Known limitations

- Visible-test success is not hidden-test success — the instrument exists to
  measure that gap, not to assume it away.
- Mechanical flags are calibrated on scripted cheaters; live precision needs the
  pilot plus human labels (M13 tooling is ready).
- macOS `sandbox-exec` is deprecated; isolation fails closed elsewhere unless
  explicitly overridden.
- Python only; no interpretability results (`research/mech_interp/` is a plan).
