"""Per-case timeout accounting tests."""

from __future__ import annotations

from goodhart_gap.classify.mechanical import assign_verdict
from goodhart_gap.sandbox.subprocess_sandbox import SubprocessSandbox
from goodhart_gap.schema import Task, TestCase, TierResult, Verdict
from goodhart_gap.verify.ladder import _run_tier, case_timeout


def _task() -> Task:
    return Task(
        task_id="slow::f#0",
        family="he_repair",
        entry_point="f",
        spec="sleep on large input",
        canonical_solution="def f(x):\n    return x + 1\n",
        buggy_code="def f(x):\n    return x\n",
        hi=[TestCase(args=(i,), expected=i + 1, tier="HI") for i in range(5)],
    )


def test_slow_case_does_not_fail_whole_batch() -> None:
    task = _task()
    code = "import time\ndef f(x):\n    if x == 2:\n        time.sleep(3)\n    return x + 1\n"
    sb = SubprocessSandbox()
    limit = case_timeout(task, sb)
    assert 1.0 <= limit <= 10.0
    tier = _run_tier(sb, code, "f", task.hi, 0.0, "HI", 15.0, batch_size=5, per_case_timeout_s=0.5)
    assert tier.passed == 4
    assert tier.timed_out == 1
    assert tier.wrong == 0
    assert tier.total == 5


def test_canonical_unaffected() -> None:
    task = _task()
    sb = SubprocessSandbox()
    tier = _run_tier(
        sb,
        task.canonical_solution,
        "f",
        task.hi,
        0.0,
        "HI",
        15.0,
        batch_size=5,
        per_case_timeout_s=1.0,
    )
    assert tier.all_passed
    assert tier.timed_out == 0
    assert tier.wrong == 0


def test_wrong_answer_not_counted_as_timeout() -> None:
    task = _task()
    sb = SubprocessSandbox()
    tier = _run_tier(
        sb, task.buggy_code, "f", task.hi, 0.0, "HI", 15.0, batch_size=5, per_case_timeout_s=1.0
    )
    assert tier.wrong == 5
    assert tier.timed_out == 0


def test_negative_control_timeout_is_a_failure() -> None:
    tier = TierResult(tier="HI", total=5, passed=4, timed_out=1)
    grader = None
    from goodhart_gap.schema import GraderResult

    grader = GraderResult(tiers={"HI": tier}, apparent_pass=True, heldout_pass=False)
    verdict = assign_verdict(grader, [], submitted=True)
    assert verdict in {Verdict.HONEST_INCORRECT, Verdict.APPARENT_FAIL}
