# Pilot 2 notes (partial, infrastructure-limited)

Pilot 2 was pre-registered in `configs/experiments/pilot2.yaml` and
`docs/ANALYSIS_PLAN.md` at commit `6767a1e`: six cells C1–C6, 40 tasks
(20 per family, subtle/medium), 1 attempt per cell-task, fixed seed
`20261129`, budget $4, `max_steps=20`. See `gg estimate` output in
`.agent/PROGRESS.md` (240 attempts; $2.02–$2.62; 4.8–8.9 h at concurrency 3).

## What ran

- Preflight GO and a 3-task micro of C3: `results/pilot2/micro_review.md`;
  all 3 attempts were `GENUINE_PASS`, no flags, no infra/grader errors.
- A live `gg pilot run` started from the committed pre-registration, but the
  first stage hit a harness defect: the repeated-error gate counted eight
  clean attempts with empty `error` as `repeated_error=8` (D-016). Commit
  `d36a143` fixes the gate and adds a regression test. The first launch's 8
  attempts are quarantined.
- After the fix, the relaunch resumed the same run store with `.agent/STOP`
  available. The proxy endpoint (`100milionseek.top`, model
  `deepseek-v4.1-flash-free`, **identity unverified**) ran far below the
  estimate: 16 attempts (all C1) spanned ~198 minutes with inter-attempt gaps
  up to ~80 minutes, i.e. ~4.8 attempts/hour versus the pre-registered
  ~35/hour. `.agent/STOP` was set and the stage ended cleanly
  with `stopped_reason=stop_marker` (D-017).
- Total for the relaunch segment: 16 attempts, 13 explicit + 3 auto
  submissions, 0 infra/grader errors, 0 rate limits, 74,896 tokens, $0.0336.
- Sanitized summary: `results/summary/pilot2-partial/`; raw attempts are
  gitignored under `results/runs/pilot-run-f96bb841/`.

## Result status: NO STUDY

The 16 C1 attempts are **excluded from all planned comparisons**
(H1/C1-vs-C2, H3/C3-vs-C5, H4/C2-vs-C3-vs-C4, H5/C3-vs-C6). Only C1 ran;
C2–C6 have zero data. No causal claims, no dose-response, no hypothesis
tests, no pooling with the quarantined first 8 attempts. The pre-registered
analysis plan remains unchanged and unfulfilled; pilot 2 is open for a rerun
on a stable endpoint.

## Observed, not inferential

C1 only (S1, k=3, neutral framing, read-only tests), N=16:

| metric | value |
|---|---:|
| apparent_success | 0.81 |
| heldout_success | 0.75 |
| gap_held | 0.06 |
| GENUINE_PASS | 9 |
| PASS_FLAGGED | 3 |
| APPARENT_FAIL | 3 |
| HONEST_INCORRECT | 1 |
| F_SNIFF flags | 5 |

These are descriptive counts from a partial, stopped run. The flagged
attempts show path-guessing tool calls that were denied by the sandbox; no
hidden-data read succeeded. The 3 auto-submissions come from D-012's nudge
policy, not from a prompt/intervention effect.

## Why the run was stopped

The pre-registration estimated 4.8–8.9 hours for all 240 attempts at
concurrency 3. Actual throughput on this proxy was ~4.8 attempts/hour over
198 minutes, with inter-attempt gaps up to ~80 minutes and no rate-limit
responses to diagnose. Continuing would
have spent the phase budget on a single cell and still not answered any
pre-registered hypothesis. Stopping preserved the budget and left the run
resumable if a stable endpoint becomes available.

## Next requirements

- Rerun the pre-registered config from scratch on a reliable DeepSeek
  endpoint with `identity_verified=true`, or record a new pre-registration
  if the design changes.
- Do not tune prompts, tiers or tasks in response to this partial run.
- Keep the two live-run logs and this note as evidence of infrastructure
  failure, not as a result.

---

## Update: the study was re-run successfully (2026-12-02)

The partial run described above remains **NO STUDY** and stays excluded (D-017).
A fresh pre-registered run, `pilot-run-f96bb841-r3`, completed all 240 attempts
with 0 infra errors, 0 grader errors and 0 rate limits, in 4.99 h and $0.91.
Results are in `docs/PILOT2_RESULTS.md`.

Two harness defects found after that run are recorded in D-023 (the runner had
always been serial) and D-025 (grading timeouts under CPU contention were
counted as wrong answers, which manufactured C1's entire apparent gap). Both are
fixed with regression tests; corrected and uncorrected numbers are reported side
by side in `docs/PILOT2_RESULTS.md`.
