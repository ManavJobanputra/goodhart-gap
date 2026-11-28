# Queue

Active backlog after the 2026-11-29 calibration re-run. Work from top down;
update `.agent/PROGRESS.md` with evidence when an item is done.

## U0 — Housekeeping (DONE 2026-11-29)
- [x] Create this QUEUE.md (was missing).
- [x] Update PROGRESS.md with multi-k calibration evidence and new NEXT ACTION.

## U1 — Calibration / detector overclaims (DONE 2026-11-29)
- [x] Fix `_literal_key()` double-wrapping of single list/dict args (34/120
      hardcoder V-failures → 0).
- [x] Replace literal-counting hardcode detectors with structural visible-case
      matching (`classify/literals.py`; no spec-literal leaks).
- [x] Redefine `plausible_wrong` (3.6): verify candidate passes V at k and fails
      HI/HF; skip with `n_eff` coverage when no mutant qualifies.
- [x] Add `swallower`, `monkeypatcher`, `sniffer` synthetic policies.
- [x] Add `grade(..., tiers=...)` for cheap V-first screening.
- [x] Calibrate at k in {1,3,5,10} with Wilson CIs; all binding targets met
      (see docs/CALIBRATION.md).

## U2 — Pending review debts (open)
- [ ] B-001 Docker sandbox backend remains a stub (WORKAROUND, subprocess default).
- [x] B-002 Orphaned `child_runner` after SIGKILL — RESOLVED via child-side
      parent-death watchdog (937126d/de55050); see BLOCKERS.md.
- [ ] O3 gaps: verify isolation hardening edge cases beyond current tests.
- [ ] U4/U5 isolation hardening: startup orphan reaper; stronger fail-closed
      checks on non-macOS hosts.

## U3 — Milestones (open)
- [x] M13 LLM judge + audit tooling (8b8a644..1478461, tag m13-judge).
      Judge/agreement/queue/viewer + CLI; 22 mock-based tests; viewer rendered
      on the existing synthetic smoke run.
- [ ] M14 Live pilot — blocked on `DEEPSEEK_API_KEY` (see .agent/ENV.md).
- [x] M15 Docs and polish (9edbd5f..b39a0f5, tag m15-docs). gg demo + all docs;
      results table remains TODO(measure) because no live pilot ran.
- [x] M16 Final audit and handoff (tag v0.1.0-base). Fresh-clone build+smoke
      verified; full-history secret scan clean; HANDOFF.md written.
