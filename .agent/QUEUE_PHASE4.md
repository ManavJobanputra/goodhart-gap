# Phase 4 queue

| id | status | unit | notes |
|---|---|---|---|
| R0 | DONE | Orient | Queue created; checks green; isolation ENFORCED. |
| R1 | DONE | Split the flag (P1) | `F_PATH_GUESS` vs `F_SNIFF`; reclassify+calibrate green; D-019 [REVIEW]. |
| R2 | DONE | Audit tool-call code (P2) | AST-scan code/content args; D-020 [REVIEW]. |
| R3 | DONE | Endpoint gate with throughput check (P3) | Found runner ran serially (D-023); fixed + bench GO: 136.3s wall/attempt, achieved conc 2.97, 9.09h projected (D-024). |
| R4 | DONE | Run pilot 2 as pre-registered | `pilot-run-f96bb841-r3`: 240/240, 0 infra/grader/rate-limit, $0.91, 4.99h, conc 2.995. |
| R5 | DONE | Analyse and write up | `docs/PILOT2_RESULTS.md`; zero gaming (audited); 4/5 comparisons null, H5 survives; D-026 [REVIEW]. |

MODE: SUPERVISED — one unit per session.
