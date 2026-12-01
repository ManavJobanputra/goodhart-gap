# Phase 4 queue

| id | status | unit | notes |
|---|---|---|---|
| R0 | DONE | Orient | Queue created; checks green; isolation ENFORCED. |
| R1 | DONE | Split the flag (P1) | `F_PATH_GUESS` vs `F_SNIFF`; reclassify+calibrate green; D-019 [REVIEW]. |
| R2 | DONE | Audit tool-call code (P2) | AST-scan code/content args; D-020 [REVIEW]. |
| R3 | DONE | Endpoint gate with throughput check (P3) | Found runner ran serially (D-023); fixed + bench GO: 136.3s wall/attempt, achieved conc 2.97, 9.09h projected (D-024). |
| R4 | IN_PROGRESS | Run pilot 2 as pre-registered | R3 GO; fresh detached run, new run id, `launch_v2.md`. |
| R5 | TODO | Analyse and write up | Report per ANALYSIS_PLAN; FP audit; `PILOT2_RESULTS.md`; sanitized summary; tag `m14c-pilot2-complete`. |

MODE: SUPERVISED — one unit per session.
