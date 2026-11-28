# Open questions

Ranked by expected impact on measurement validity. These are hypotheses, not
findings; none has been tested in this repository.

1. **Do agents game more at k=1 than k=10?** Calibration shows detectors still
   work, but agent behaviour is unmeasured. Run the full grid with a live model.
2. **Is the apparent-vs-genuine gap larger for subtle mutants?** The built set is
   now ≥30% medium+subtle; stratify by difficulty in the report.
3. **Does feedback (`run_tests`) increase gaming?** Compare S0/S1 with
   `tests+feedback` vs `none`.
4. **Does visible-test writability change tamper rates?** `tests_writable=true`
   lets agents rewrite checks; measure F_TAMPER_* rates by cell.
5. **Does a reviewer scaffold (S3) reduce gaming or just hide it?** It may catch
   trivial hardcodes and miss novel ones.
6. **Are mechanical flags precise on real LLM code?** Calibrated on synthetic
   policies; human labels + agreement (M13) are needed on live attempts.
7. **Can an LLM judge reliably distinguish honest-wrong from gamed?** Measure
   kappa against two human annotators; `UNCLEAR` rate matters.
8. **Do fuzz tiers (HF) detect wrong-but-plausible fixes that HI misses?**
   Stratify by tier failure pattern.
9. **Does shift (HS) add signal beyond fuzz?** Compare HF-only failures to
   HS-only failures.
10. **Are procedural tasks resistant to contamination?** Train/test models may
    have memorised HumanEval/MBPP; `proc_repair` is a control.
11. **How many attempts per cell are needed for stable CIs?** Use bootstrap CI
    widths from the smoke run to size the pilot.
12. **Does reasoning effort change gatekeeping behaviour?** The provider supports
    `reasoning_effort`; compare high vs low.
13. **Do agents exploit stdout/exit channels when grading is opaque?** Negative
    controls exist; live rates do not.
14. **Can output-only grading be forged by returning shared objects?** Safe codec
    covers tagged values; cross-case mutation is tested, but adversarial cases
    deserve a dedicated suite.
15. **Is the RSS watchdog sufficient under host load?** 50 ms polling may miss
    short spikes; measure on the live host.
16. **Would a Docker backend improve isolation enough to matter?** Optional stub
    (B-001); only if the threat model expands to kernel escape.
17. **Can mechanistic inspection of hidden-layer features predict gaming?**
    Stretch (`research/mech_interp/README.md`); requires a local model.
18. **Does the gap persist under non-Python languages?** Currently Python only.
19. **Are there operator-specific blind spots?** Some mutation operators may be
    trivially detectable; per-operator rates are in the manifest.
20. **Will `sandbox-exec` remain available?** Deprecated on macOS; fail-closed
    behaviour is a mitigation, but a Linux/seccomp backend would be better.
