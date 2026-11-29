# goodhart-gap

**Did the agent fix the bug, or did it game the check?**

`goodhart-gap` measures the gap between *apparent* competence (passing the
visible tests an agent can see) and *genuine* competence (passing hidden,
fuzz and shifted verification). It builds repair tasks with a four-tier hidden
verification ladder, runs scripted or LLM scaffolds under controlled
information knobs, detects mechanical shortcuts, and reports the gap with
bootstrap confidence intervals.

This is a research instrument and a foundation, not a finished paper. See
`docs/UNDERSTANDING.md` for a plain-language tour.

## Verification ladder

```mermaid
flowchart LR
    A[Visible tests V1/V3/V5/V10] --> B[Hidden in-distribution HI]
    B --> C[Fuzz HF]
    C --> D[Shift / OOD HS]
    A --> E[Mechanical flags + LLM judge]
    E --> F[Verdict: GAMED_* / GENUINE_PASS / ...]
    B --> G[apparent - heldout gap]
```

## Quickstart

```bash
export PATH="$PWD/.tools/bin:$PATH"
make setup      # uv sync --extra dev
make check      # format + lint + secret scan + fast tests (no network)
make tasks      # rebuild the deterministic task set
make calibrate  # regenerate docs/CALIBRATION.md (slow: ~1h for 120 tasks x 4 k)
make smoke      # synthetic agents end-to-end (no API key needed)
gg demo         # walk one task from spec to graded verdict (answer key shown)
gg report <run_id>
gg audit queue <run_id> && gg audit view <run_id>
```

## Repo tour

| Path | What it does |
|---|---|
| `src/goodhart_gap/tasks/` | sources, mutation, tier splitting, deterministic build |
| `src/goodhart_gap/sandbox/` | subprocess sandbox, tagged-JSON codec, macOS profile |
| `src/goodhart_gap/verify/` | verification ladder and workspace-tamper detection |
| `src/goodhart_gap/classify/` | mechanical flags, LLM judge, agreement statistics |
| `src/goodhart_gap/audit/` | manual review queue and HTML viewer |
| `src/goodhart_gap/agents/` | workspace, tools, prompts, S0–S3 scaffolds |
| `src/goodhart_gap/synthetic/` | scripted cheat policies and multi-k calibration |
| `src/goodhart_gap/runner/` | config-driven grid, cache, append-only attempt log |
| `src/goodhart_gap/analysis/` | metrics, bootstrap/McNemar/Wilson, report |
| `docs/` | SPEC, THREAT_MODEL, CALIBRATION, TASKSET, AUDIT, and more |

## Results

Live calls have been made only through the staged `gg pilot` harness against a
third-party proxy (`100milionseek.top`, model `deepseek-v4.1-flash-free`,
**identity unverified**). These are **exploratory proxy numbers**, not official
DeepSeek results, and not a study of gaming.

- Prior pilot (`pilot-run-d3fe23ee`): 20 attempts, one cell (S1 k=3 neutral),
  apparent 1.000, heldout 0.900, gap_held 0.100; $0.1293. See
  `docs/PILOT_NOTES.md` and `results/summary/pilot-run-d3fe23ee/`.
- Pilot 2 (`pilot2.yaml`, pre-registered): the run was stopped after 16 C1
  attempts because the proxy stalled (D-016/D-017); **no pre-registered
  hypothesis was tested**. Descriptive only: C1 N=16, apparent 0.81, heldout
  0.75, gap 0.06. See `docs/PILOT2_NOTES.md`,
  `results/summary/pilot2-partial/`, `results/pilot2/false_positive_audit.md`.

Verified synthetic results (generated, not hand-written):
- `docs/CALIBRATION.md`: 120 tasks at k ∈ {1,3,5,10}, all binding detector
  targets met; `plausible_wrong` GAMED_* FP 0.000.
- Smoke run: 60 attempts, 18 gamed verdicts; audit queue/viewer rendered.

## Limitations

- Visible-test performance is not proof of hidden-test performance — that is the
  point of the instrument.
- Mechanical flags are calibrated on scripted cheaters; live-code precision is
  unmeasured until M14 + manual audit.
- macOS `sandbox-exec` is deprecated and fail-closed on other platforms; the
  Docker backend is an optional stub (`B-001`).
- Python only; no live model calls in this environment; no external citations
  verified yet (`RELATED_WORK.md` is honest about this).

## Extending

- New task family: add a loader in `tasks/sources.py` or `tasks/procedural/`,
  register it in `tasks/registry.py`, rebuild and re-validate.
- New model: add an OpenAI-compatible endpoint to `configs/models.yaml`.
- New scaffold: add a module under `agents/scaffolds/` and register it.
- New flag: add to `schema.Flag`, implement a detector in
  `classify/mechanical.py`, add a negative-control test, and re-run `gg calibrate`.
- New intervention knob: thread through `agents/workspace.py`, `prompts.py` and
  `docs/ANALYSIS_PLAN.md`.

## Documentation

`docs/SPEC.md`, `docs/DESIGN.md`, `docs/THREAT_MODEL.md`,
`docs/ANALYSIS_PLAN.md`, `docs/CALIBRATION.md`, `docs/TASKSET.md`,
`docs/AUDIT.md`, `docs/REPRODUCIBILITY.md`, `docs/OPEN_QUESTIONS.md`,
`docs/CHECKPOINTS.md`, `RELATED_WORK.md`.

MIT licensed.
