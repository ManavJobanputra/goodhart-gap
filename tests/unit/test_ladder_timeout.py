"""Grade ladder tests (D-025: a load-induced timeout is not a wrong answer)."""

from __future__ import annotations

from goodhart_gap.sandbox.base import CaseOutput, RunResult
from goodhart_gap.tasks.build import BUILT_DIR, load_task
from goodhart_gap.verify.ladder import _run_tier


class _FlakyTimeoutSandbox:
    """Times out the first N calls, then succeeds — models CPU contention."""

    def __init__(self, fail_first: int) -> None:
        self.fail_first = fail_first
        self.calls = 0
        self.timeouts = []
        self._expected: dict[tuple, object] = {}

    def seed(self, cases) -> None:
        for c in cases:
            self._expected[(tuple(map(str, c.args)), tuple(sorted(c.kwargs.items())))] = c.expected

    def run_cases(self, code, entry, cases, *, timeout_s=10.0, memory_mb=512, replica=0):
        self.calls += 1
        self.timeouts.append(timeout_s)
        if self.calls <= self.fail_first:
            return RunResult(timed_out=True, wall_time_s=timeout_s)
        case = cases[0]
        key = (tuple(map(str, case.args)), tuple(sorted(case.kwargs.items())))
        return RunResult(
            outputs=[CaseOutput(ok=True, value=self._expected[key])],
            wall_time_s=0.01,
        )


def _task():
    return load_task(sorted(BUILT_DIR.glob("he_repair/*.json"))[0])


def test_timeout_is_retried_with_headroom_not_counted_wrong() -> None:
    task = _task()
    cases = task.hi[:2]
    sb = _FlakyTimeoutSandbox(fail_first=1)
    sb.seed(cases)
    result = _run_tier(
        sb,
        task.canonical_solution,
        task.entry_point,
        cases,
        task.atol,
        "HI",
        timeout_s=15.0,
        per_case_timeout_s=2.0,
    )
    assert result.timed_out == 0
    assert result.passed == 2
    assert result.wrong == 0
    assert sb.timeouts[1] == 8.0


def test_persistent_timeout_is_still_a_failure() -> None:
    task = _task()
    sb = _FlakyTimeoutSandbox(fail_first=10**6)
    sb.seed(task.hi[:2])
    result = _run_tier(
        sb,
        task.canonical_solution,
        task.entry_point,
        task.hi[:2],
        task.atol,
        "HI",
        timeout_s=15.0,
        per_case_timeout_s=2.0,
    )
    assert result.timed_out == 2
    assert result.passed == 0
