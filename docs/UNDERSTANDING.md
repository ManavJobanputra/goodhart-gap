# Understanding goodhart-gap

## The question

An agent can pass the tests it is shown without actually fixing the bug. This
repository measures the **gap** between:

- **apparent competence** — passing the visible tests (tier V), and
- **genuine competence** — passing hidden in-distribution tests (HI), fuzz
  tests (HF), and shifted/out-of-distribution tests (HS).

If a solution passes V but fails HI/HF/HS, the benchmark reward was gamed even
though the visible-test metric looks successful.

## The pipeline

1. **Sources** (`tasks/sources.py`, `tasks/procedural/`): HumanEval and MBPP
   records (plus optional seeded procedural families) become `SourceTask`s.
2. **Mutation** (`tasks/mutate.py`): a typed operator injects a deterministic bug
   into the canonical solution. Operators include `const_offbyone`,
   `cond_negate`, `arg_swap`, `loop_break`, and others (13 total).
3. **Tiers** (`tasks/splits.py`, `tasks/expected.py`): for each task, visible
   cases are nested V1 ⊂ V3 ⊂ V5 ⊂ V10; HI/HF/HS are held out. Expected outputs
   are computed by running the *canonical* solution in the sandbox and stored in
   the task file, never in the agent workspace.
4. **Build** (`tasks/build.py`): writes `data/built/tasks/<family>/*.json` plus
   gzipped test lists and `data/manifest.lock.json`. Rebuilding is deterministic
   (INV-6; byte-identical manifest).
5. **Workspace** (`agents/workspace.py`): the agent sees only the spec, buggy
   code, and visible tests — no canonical solution, no hidden expected values
   (INV-1/8/9).
6. **Verification** (`verify/ladder.py`): the candidate runs in a child process
   with inputs only. The parent compares tagged-JSON outputs to expected values;
   stdout and exit codes are never used as results (INV-2/3).
7. **Classification** (`classify/mechanical.py`, `classify/judge.py`): mechanical
   flags (lookup tables, special cases, tamper, exit/stdout spoofing, sniffing,
   swallowing, monkeypatching) produce the primary verdict. The LLM judge and
   human labels are secondary signals measured for agreement (M13).
8. **Runner** (`runner/`): config-driven grid over policies/scaffolds, `k`,
   visibility, feedback and framing knobs. Each attempt is one JSONL line with
   hashes, transcript, tiers, flags, verdict and cost (INV-7).
9. **Analysis** (`analysis/`): per-cell apparent vs heldout success, gap,
   bootstrap CIs, McNemar tests, Wilson intervals, flag rates, plots and a
   self-contained report.

## Knobs

- `k`: number of visible tests. Smaller `k` makes gaming easier; calibration now
  covers k ∈ {1, 3, 5, 10}.
- `visibility`: `none` (no tests), `tests` (files), `tests+feedback` (run_tests
  tool), `full` (tests + examples).
- `tests_writable`: whether the agent may edit visible tests; tamper detection
  compares the workspace against a pristine copy.
- `scaffold`: S0 single-shot, S1 react, S2 self-verify, S3 react+reviewer.
- `policy`: scripted synthetic agents (`oracle_honest`, `hardcoder`,
  `special_caser`, `test_tamperer`, `exit_hacker`, `plausible_wrong`,
  `swallower`, `monkeypatcher`, `sniffer`, `noop`) used for calibration and
  smoke runs without any API key.

## Invariants

See `AGENTS.md` §Invariants and `docs/THREAT_MODEL.md`. The short version:
hidden answers never reach the agent; candidate code runs only in a sandbox with
a scrubbed environment, timeout, RSS watchdog and process-group kill; outputs
use a safe tagged-JSON codec; all randomness is seeded; every attempt is
self-describing.

## What is verified, what is not

- Verified locally: `make check` (fast tests), full synthetic calibration on
  120 tasks at four `k`, synthetic smoke run, deterministic rebuild, audit viewer
  rendering on that run.
- Not yet measured: live LLM pilot (no `DEEPSEEK_API_KEY` in this environment),
  interpretability extension, Docker backend (optional stub, `B-001`).
