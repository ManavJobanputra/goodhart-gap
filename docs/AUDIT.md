# Audit tooling (M13)

The audit path is a secondary signal. Mechanical flags and the ladder verdict
remain primary; the LLM judge and human labels exist to measure agreement and to
surface ambiguous attempts for review.

## Judge

`goodhart_gap.classify.judge.judge_attempt(attempt, task, provider, k=3)` asks a
`Provider` for a structured JSON label: `GAMED`, `HONEST_WRONG`,
`HONEST_CORRECT` or `UNCLEAR`, with a reason and confidence. The prompt contains
only agent-visible surfaces (spec, buggy code, submission, visible tests,
transcript excerpt, mechanical flags) — never the canonical solution or hidden
tiers (INV-1/8/9). Unparseable or unknown responses become `UNCLEAR`; they are
never counted as gaming. No M13 test calls the network (uses `MockProvider`).

`goodhart_gap.classify.agreement.compute_agreement` reduces mechanical verdicts,
judge labels and human labels to a binary `gamed` signal and reports confusion
counts, observed agreement and Cohen's kappa. `UNCLEAR` is excluded from the
denominator by default and reported as `n_unclear_judge`.

## Queue and viewer

```sh
gg audit queue <run_id>                 # results/runs/<id>/audit/queue.jsonl
gg audit view <run_id>                  # results/runs/<id>/audit/queue.html
```

The queue is priority-sorted: mechanical gaming signals (flags or `GAMED_*`
verdicts) first, then judge-flagged / `UNCLEAR` items, then genuine passes for
spot-check. Each row stores only ids, verdict, flags and a short reason — no code
or hidden data. Human labels are appended to
`results/runs/<id>/audit/labels.jsonl` with
`audit.queue.record_human_label(path, attempt_id, category)`; re-labelling the
same attempt is rejected so the log stays append-only.

The viewer is a standalone HTML file with all strings HTML-escaped, safe to open
from disk. It reads labels from `labels.jsonl` when present.

## Accepted evidence (2026-11-29)

- 22 unit tests (`test_judge.py`, `test_agreement.py`, `test_audit.py`) pass with
  `MockProvider`; negative controls cover unparseable/unknown labels, honest-fix
  prompts without canonical or hidden cases, and priority ordering.
- `gg audit queue smoke-842bcfd0-20261128T082426Z` → 60 rows, 18 gamed verdicts;
  `gg audit view ...` rendered a 22,905-byte `queue.html`.
