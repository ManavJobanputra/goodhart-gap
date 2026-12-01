# Pilot 2 launch record (v2 — Phase 4 R4)

- Launch command: `gg pilot run --config configs/experiments/pilot2.yaml`
- Pre-registration: unchanged from Phase 3 commit `6767a1e`
  (`configs/experiments/pilot2.yaml`, `docs/ANALYSIS_PLAN.md`). No prompt,
  tier, task or knob was tuned after pre-registration.
- Launch commit: `408298a`
- Started: 2026-12-02T01:40:37+0530
- Run store: `results/runs/pilot-run-f96bb841-r2/` (fresh run id; gitignored)
- Config hash: `f96bb841` (pilot2.yaml with stage overrides concurrency=3,
  budget_usd=6.0)
- Stage caps: `token_cap=8,000,000`, `budget_usd=6.00`, `concurrency=3`
  (effective concurrency `min(3, 5-1)=3`)
- Phase caps at launch: `GG_PHASE_MAX_TOKENS=30,000,000`,
  `GG_PHASE_MAX_USD=8` cumulative over `results/spend.jsonl`
  (29,215,275 tok / $7.63 left at launch)
- Endpoint: `100milionseek.top`, model `deepseek-v4.1-flash-free` —
  **third-party proxy, model identity unverified**

## Why a new run id

The Phase 3 store `pilot-run-f96bb841` is permanently excluded (D-017), and its
first 8 attempts are quarantined (D-016). This run uses a fresh id so no old
attempt can be counted, and so the R3 throughput measurement is of this run
only.

## Pre-launch evidence

- `gg doctor`: isolation ENFORCED.
- `gg pilot preflight`: GO, host `100milionseek.top`, identity unverified.
- Fresh micro `pilot-micro-70824fce-r2`: 3/3 explicit submissions, 159.7
  s/attempt, projected 3.55 h for 240 attempts at concurrency 3 — GO
  (`results/pilot2/endpoint_gate_r3.md`, D-022).

## Operating rules for this run

- Detached; supervisor waits on `.agent/WAIT_FOR_PID`. No polling loops.
- `.agent/STOP` stops it cleanly; a stop is recorded, not hidden.
- Harness defects only may be fixed, with a regression test. If the endpoint
  stalls, stop and label the run partial — no science changes.
