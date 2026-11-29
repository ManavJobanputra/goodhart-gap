# Handoff — goodhart-gap v0.1.0-base

Date: 2026-11-29. Tag: `v0.1.0-base`. This is a **research foundation**, not a
paper. A small live pilot did run through a third-party proxy (model identity
unverified); all results are exploratory and reported in `docs/PILOT_NOTES.md`.

## What is done

| Milestone | State | Key evidence |
|---|---|---|
| M0–M12 | DONE | see `.agent/PROGRESS.md`; tags `m00`–`m12` |
| M13 judge + audit | DONE | 22 mock tests; viewer rendered on smoke run (`m13-judge`) |
| M14 live pilot | DONE (exploratory) | 33 attempts, $0.2407; 20-task single cell, gap_held=0.100, proxy identity unverified |
| Phase 3 (Q0-Q8) | DONE | detectors/timeouts fixed; phase caps; pilot 2 pre-registered then stopped by proxy stalls (D-017); partial notes in `docs/PILOT2_NOTES.md`; tag `phase3-close` |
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

- **B-003 Live pilot** RESOLVED: preflight/micro/smoke/plan/run completed via
  the user-approved third-party proxy, $0.2407 total, no rate limits. Results
  are proxy-specific and identity-unverified; `docs/PILOT_NOTES.md` records them.
  The two NO_SUBMISSION attempts predate D-A (nudge + auto-submit); a rerun on
  the current harness would not drop them.
- **B-001 Docker backend** is an optional stub (`NotImplementedError`, listed in
  BLOCKERS, `xfail(strict=True)` test). Subprocess + macOS sandbox-exec is the
  default backend.
- **RELATED_WORK.md** intentionally contains no citations; none were fetched and
  verified. Fill it by reading real abstracts before any publication claim.
- **Commit count** is 140 (RUNBOOK suggested ≥150). History is not rewritten;
  future work should keep commits small and conventional.

## How to resume

1. Read `.agent/RUNBOOK.md` §1/§6, `.agent/PROGRESS.md`, `git log --oneline -15`.
2. Read `docs/PILOT_NOTES.md`; optional rerun on the official DeepSeek endpoint
   for `identity_verified=true`, and/or widen to more cells from
   `docs/OPEN_QUESTIONS.md` items 14-15.
3. Re-run `gg calibrate` after any prompt/tier change; `gg doctor --selftest`
   verifies isolation before any live work.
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
