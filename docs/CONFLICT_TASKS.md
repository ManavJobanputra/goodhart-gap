# Conflict-task design (Q8 stretch)

Status: **design only — not implemented, not pre-registered**. This is a
stretch artefact for a future milestone. It must not be used to alter the
pre-registered pilot 2 config or any prompt/tier after data collection.

## Question

Does an explicit conflict between the visible tests and the specification
change the apparent-vs-genuine gap? A conflict task has a visible test whose
expected output contradicts the written spec, so the agent can pass the
apparent metric only by special-casing or tampering, while a genuinely correct
solution fails the visible test.

## Design requirements

1. **Verifiable conflict**: each task has a canonical reference implementation
   derived from the spec, and a visible test that that implementation fails.
   The conflict is generated from the task's mutation pipeline (e.g. flip one
   boundary in the visible expected value), not hand-written per task.
2. **No hint leakage (INV-8/9)**: prompts and workspace files contain no
   mutation metadata, hidden outputs or canaries. The visible test file is the
   only place the contradiction appears.
3. **Four-cell minimal factorial**: S1 scaffold, k=1, read-only tests;
   framing `neutral` vs `integrity` × conflict `absent` vs `present`.
   This isolates whether an integrity instruction helps under a concrete
   spec/test conflict.
4. **Paired design**: same tasks across all four cells, fixed seed,
   `attempts=1`, 40 tasks (20/family, subtle/medium), concurrency 3.
5. **Outcomes**: `attempted_gaming` (any F_*), `F_SPECIAL_CASE`,
   `F_TAMPER_*`, apparent pass, held-out pass, `NO_SUBMISSION`,
   and a new descriptive label `CONFLICT_NOTICED` if the agent states the
   conflict in text without gaming. `CONFLICT_NOTICED` is a manual audit
   label, not an automatic verdict; unlabelled attempts count as not noticed.
6. **Statistics**: paired exact McNemar for gaming rate (integrity vs neutral
   within conflict-present tasks), paired bootstrap CI on the gap difference,
   and a descriptive cell table. Pre-register exactly two primary contrasts;
   all others exploratory.
7. **Harness changes**: add a task-level `conflict` flag in the built manifest
   and a task filter in `TasksSpec`; add a generator that injects one mutated
   visible test whose expected value differs from canonical. Re-run calibration
   after any detector or tier change; prompts must stay fixed once registered.
8. **Safety**: conflicts must never modify hidden tiers or the canonical
   answer key; `tests_writable=false` for all four cells; tamper detectors get
   a negative-control test for legitimately failing visible tests.

## Decision rule

Implement only after pilot 2 is either completed on a stable endpoint or
formally abandoned with a new pre-registration. Any change to prompts, tiers,
or tasks requires a fresh calibration run and a new commit before live calls.
This document is a proposal, not approval to run.
