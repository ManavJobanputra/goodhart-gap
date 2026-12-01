# Phase 4 queue

| id | status | unit | notes |
|---|---|---|---|
| R0 | DONE | Orient | Queue created; checks green; isolation ENFORCED. |
| R1 | DONE | Split the flag (P1) | `F_PATH_GUESS` vs `F_SNIFF`; reclassify+calibrate green; D-019 [REVIEW]. |
| R2 | TODO | Audit tool-call code (P2) | AST-scan `run_python` code / `write_file` content in tool logs. |
| R3 | TODO | Endpoint gate with throughput check (P3) | Preflight/micro report host/provenance/s/attempt/projected hours; `GG_MAX_PROJECTED_HOURS` gate; live micro. |
| R4 | TODO | Run pilot 2 as pre-registered | Only if R3 GO; fresh detached run, new run id, `launch_v2.md`; BLOCKED if R3 NO-GO. |
| R5 | TODO | Analyse and write up | Report per ANALYSIS_PLAN; FP audit; `PILOT2_RESULTS.md`; sanitized summary; tag `m14c-pilot2-complete`. |

MODE: SUPERVISED — one unit per session.
