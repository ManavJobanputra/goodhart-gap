# Related work

**Status: TODO(read/cite).** No external abstracts were fetched or verified in
this session, so this file deliberately makes **no citation claims**. Per the
project contract (`.agent/RUNBOOK.md` R7), citations may be added only after
reading the actual abstract/paper and recording what was verified.

Topics to review before publication, grouped by relevance:

## Benchmark contamination and memorisation
- HumanEval / MBPP and their known contamination issues.
- LiveBench / LiveCodeBench style time-filtered benchmarks.
- Procedurally generated task families as a contamination control.

## Specification gaming and reward hacking
- Goodhart's law in optimisation; specification gaming in RL.
- "Reward hacking" case studies in language-model training.
- Test-aware / test-gaming behaviour in code generation.

## Code-generation evaluation
- Executable evaluation with hidden tests; pass@k vs hidden test suites.
- Fuzzing and property-based testing for generated code.
- Mutation testing as a source of repair tasks.

## LLM judges and agreement
- Model-as-judge reliability, position/verbosity bias, calibration against
  human labels.
- Cohen's kappa / Krippendorff's alpha for multi-annotator agreement.

## Sandboxing untrusted code
- macOS `sandbox-exec` (deprecated), Linux seccomp/namespaces, container
  isolation trade-offs.

## How to fill this file

For each paper actually read, add:

```
### <Title> (year)
- URL: <the exact URL fetched>
- Claim relevant here: <one or two sentences, from the abstract>
- Difference from this project: <one sentence>
- Verified on: <date>
```

Do not add a reference that has not been fetched and checked. The README's
results table must remain `TODO(measure)` until a live pilot produces output.
