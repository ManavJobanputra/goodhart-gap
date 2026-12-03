# Phase 5 queue

| id | status | unit | notes |
|---|---|---|---|
| S0 | DONE | Orient | Baseline reproduced: `make check` fails locally under load; CI red since `212e9de`. |
| S1 | DONE | Hermetic tests (T1) | Fresh-clone green with `HOME=$(mktemp -d)`, no `data/built`. |
| S2 | TODO | Sibling-read gap (T2) | Per-attempt temp root; INV-10. |
| S3 | TODO | Deferred grading (T3) | Grade after the generation pool drains. |
| S4 | TODO | Docs + public hygiene (T4) | README, throughput corrections, proxy host placeholder. |
| S5 | TODO | Final audit | Fresh clone full suite, tag `v0.2.0-polished`. |

## S0 baseline (2026-12-03)

Local `make check` (under machine load, load avg ~6.6):

| test | local | CI | root cause |
|---|---|---|---|
| `test_ladder_timeout.py::test_timeout_is_retried...` | fail | fail | `IndexError` — `data/built/he_repair/*.json` absent (gitignored) |
| `test_ladder_timeout.py::test_persistent_timeout...` | fail | fail | same |
| `test_tamper.py::test_path_sniffing_traversal_detected` | fail under load | fail | `F_PATH_GUESS` vs expected `F_SNIFF`; depends on `$HOME` location |
| `test_redaction.py::test_attempt_record_never_contains_key` | timeout (120s) | pass | load-induced; passes alone in 1.5s |
| `test_runner.py::test_synthetic_run_end_to_end` | timeout (120s) | pass | load-induced; passes alone in 20s |

CI: `gh run list --limit 5` → 5/5 `failure`, every push since `212e9de`.

Also noted: local `make check` itself can exceed a 120s tool timeout under
machine load. Not a repo defect; run it detached or with a larger timeout.

MODE: SUPERVISED — one unit per session.

## S1 evidence

| target | measured | met? |
|---|---|---|
| fresh clone, no `data/built`, fresh `$HOME`: `make check` | green (375 tests, 2 skips) | YES |
| fresh clone: `make test-all` | green (exit 0) | YES |
| CI green | run `47137225779` ✓ 1m37s (5 prior runs red) | YES |
| `$HOME` independence | 3 different homes, same results | YES |
| regression test | `test_relative_escape_classification_is_home_independent` | YES |
| S1 row | DONE | |
