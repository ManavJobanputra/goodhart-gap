# Reproducibility

## Environment

- Python 3.13 (the machine has no 3.12); `uv` is installed project-locally at
  `.tools/bin/uv` (see `.agent/DECISIONS.md` D-001/D-002).
- `make setup` runs `uv sync --extra dev`; dependencies are pinned by
  `uv.lock` and `[tool.uv] exclude-newer = "2026-11-12T00:00:00Z"`.
- macOS with `sandbox-exec`: OS isolation is enforced by default. On hosts
  without it (Linux CI), the sandbox fails closed unless
  `GG_ALLOW_UNSAFE_SANDBOX=1` is set explicitly (loud warning).

## Deterministic pipeline

```bash
export PATH="$PWD/.tools/bin:$PATH"
make setup
make check                    # format, lint, secret scan, fast tests
make tasks                    # rebuild data/built and manifest.lock.json
make check                    # INV-6: second build must be byte-identical
uv run gg tasks validate --sample 100
make calibrate                # regenerate docs/CALIBRATION.md
make smoke                    # synthetic end-to-end run (no API key)
uv run gg report <run_id>
uv run gg audit queue <run_id>
uv run gg audit view <run_id>
```

`gg tasks build` writes `data/manifest.lock.json`. Two consecutive builds must
produce the same hash; the build-time sandbox runs are content-addressed in
`data/built/run_cache` so a warm rebuild replays exact outputs (INV-6).

All seeds are explicit: `BUILD_SEED = 1729` for build/split selection,
`sample_seed` in experiment configs, `task.seed` per task, `seed=0` for
calibration sampling, and bootstrap seed 1729 in `analysis/stats.py`.

## Data provenance

- Sources: HumanEval and MBPP, normalised by `tasks/sources.py`; exclusions are
  listed in `data/exclusions.json` and documented in `docs/TASKSET.md`.
- The final built set has 576 tasks (197 `he_repair`, 379 `mbpp_repair`), hash
  `c528be372db6d8e8`, validated 576/576.
- No dataset was downloaded during `make check`; source data is vendored in the
  repository.

## Live runs (not performed here)

`DEEPSEEK_API_KEY` is unset in this environment (see `.agent/ENV.md`), so no
paid calls were made and no pilot report exists. To run a live pilot on a machine
with a key: follow `docs/PILOT_RUNBOOK.md` stage by stage. It sets the endpoint
and model from your environment, keeps `budget_usd` at or below 6, and records
the full prompt/completion/cache-hit token split in each attempt. Every call
logs usage; the provider hard-stops at the budget. Live tests carry the `live`
marker and require `GG_LIVE=1`. Endpoints outside the registry are labelled
"model identity unverified" in every attempt record.

## Secrets and history

`make check` runs `scripts/check_no_secrets.py` over all tracked text files.
`.env` is gitignored; no key value is printed or committed. M16 will additionally
scan the full git history.
