# Pilot 2 launch record

- Launch command: `gg pilot run --config configs/experiments/pilot2.yaml`
- Pre-registration commit (first launch): `6099805`
- Relaunch commit (after D-016 gate fix): `88fb1e4`
- Run store: `results/runs/pilot-run-f96bb841/` (gitignored raw attempts)
- Config hash: `f96bb841` (pilot2.yaml with stage overrides concurrency=3,
  budget_usd=6.0)
- Stage caps: `token_cap=8,000,000`, `budget_usd=6.00`, `concurrency=3`
  (effective concurrency `min(3, GG_MAX_PARALLEL-GG_RESERVED_SLOTS)=3`)
- Phase caps at launch: `GG_PHASE_MAX_TOKENS=30,000,000`,
  `GG_PHASE_MAX_USD=8` (cumulative over `results/spend.jsonl`)
- Endpoint: `100milionseek.top`, model `deepseek-v4.1-flash-free` —
  **model identity unverified** (non-registry host and model name)

## Timeline

1. First launch from `6099805` stopped after 8 C1 attempts with
   `repeated_error=8`; root cause was a harness defect (empty `attempt.error`
   counted as a repeated error). Fixed in `d36a143` (D-016) with a regression
   test. Those 8 attempts are quarantined.
2. Relaunch from `88fb1e4` resumed the same store. The proxy stalled on several
   (16 attempts over ~198 min, inter-attempt gaps up to ~80 min), giving
   ~4.8 attempts/hour instead of the pre-registered ~35/hour. `.agent/STOP` was set after 16
   C1 attempts; stage ended `stopped_reason=stop_marker` (D-017).

## Outcome

Partial, stopped run. Only C1 has data (16 attempts); C2–C6 empty. No
pre-registered hypothesis was tested. See `docs/PILOT2_NOTES.md` and
`results/summary/pilot2-partial/`.
