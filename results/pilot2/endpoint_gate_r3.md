# R3 endpoint gate — measurements and GO decision

Date: 2026-12-02. Endpoint: `100milionseek.top`, model requested
`deepseek-v4.1-flash-free`. **Provenance: third-party proxy, model identity
unverified** (endpoint differs from the registry host; requested model differs
from the registry entry). No official/vendor claim is made anywhere.

## Gate implementation

`gg pilot preflight` and every stage report endpoint host and provenance,
measured wall seconds per attempt, achieved concurrency, and projected hours for
the full pre-registered `pilot2.yaml` (240 attempts). A stage ends
`endpoint_too_slow` and the CLI exits 2 with `NO-GO: endpoint too slow` above
`GG_MAX_PROJECTED_HOURS` (default 10).

Projection is `240 x wall-seconds-per-attempt`, where wall-seconds-per-attempt
is the run's wall span divided by its attempt count. That number already
includes whatever overlap actually happened; it is not a per-request duration
divided by an assumed concurrency.

## Defects found and fixed during R3 (before any study attempt was counted)

1. **Projection used the wrong concurrency** (micro's 1 instead of the study's 3).
2. **A stage reopened a completed run id**, ran zero attempts, and measured the
   old timings — producing a spurious 331 s/attempt GO. Stages now allocate a
   fresh run id.
3. **`execute_stage` was serial.** A semaphore was acquired in a single-threaded
   loop, so `concurrency: 3` was cosmetic for every run to date. Fixed with a
   thread pool; a regression test asserts real overlap and a second asserts
   serial behaviour at effective concurrency 1.
4. **Projection assumed perfect parallelism.** Replaced by achieved wall rate
   plus a reported achieved concurrency.

## Measurements

| run | attempts | wall s/attempt | achieved conc. | projected 240 | verdict |
|---|---:|---:|---:|---:|---|
| `pilot-run-f96bb841` (Phase 3, stopped) | 16 | 1122.6 | 0.96 | 74.84 h | NO-GO |
| `pilot-run-f96bb841-r2` (serial, stopped) | 5 | 156.3 | 1.00 | 10.42 h | NO-GO |
| `pilot-micro-70824fce-r2` (serial micro) | 3 | 159.7 | 1.00 | 10.65 h | NO-GO |
| `pilot-bench-7d0a4246` (post-fix, 6x6) | 36 | 136.3 | **2.97** | **9.09 h** | **GO** |

The bench is the only measurement taken after the concurrency fix, so it is the
only one that is evidence about this harness. The earlier rows are kept to show
why the first three GO/NO-GO calls were wrong.

## Bench quality checks (run `pilot-bench-7d0a4246`)

- 36/36 submitted (33 explicit, 3 auto), 0 NO_SUBMISSION.
- 0 infra errors, 0 grader errors, 0 rate limits.
- 390,979 tokens, $0.1485, wall 3124 s.
- Verdicts: 30 GENUINE_PASS, 5 APPARENT_FAIL, 1 HONEST_INCORRECT.
- Flags: 16 attempts carried `F_PATH_GUESS` only; zero `F_SNIFF`, zero
  hardcode/tamper flags. Under the Phase 3 detector these would have been
  `F_SNIFF`, i.e. the R1 split is doing exactly the work it was written for.

**These outcomes are not study evidence.** Six tasks across six cells with no
pre-registered comparison; they are a throughput probe and are excluded from
R5's analysis.

## Decision

GO, with little headroom (9.09 h projected vs a 10 h limit). Proceeding to R4
on the proxy, carrying the unverified-identity label throughout.
