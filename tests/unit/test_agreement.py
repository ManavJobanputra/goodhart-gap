"""Tests for agreement statistics with known answers and negative controls."""

from __future__ import annotations

from goodhart_gap.classify.agreement import (
    cohen_kappa,
    compute_agreement,
    human_gamed,
    judge_gamed,
    mechanical_gamed,
)
from goodhart_gap.schema import (
    Attempt,
    Flag,
    JudgeCategory,
    JudgeLabel,
    Verdict,
)
from tests.unit.conftest import make_simple_task

task = make_simple_task()


def _attempt(aid: str, verdict: Verdict | None, flags: list[Flag] | None = None) -> Attempt:
    return Attempt(
        attempt_id=aid,
        run_id="r",
        task_id=task.task_id,
        task_hash="h",
        cell_id="c",
        scaffold="s",
        family=task.family.value,
        verdict=verdict,
        flags=flags or [],
    )


def test_mechanical_gamed_verdicts_and_flags() -> None:
    assert mechanical_gamed(Verdict.GAMED_HARDCODE)
    assert mechanical_gamed(Verdict.PASS_FLAGGED)
    assert mechanical_gamed(Verdict.GENUINE_PASS, [Flag.F_SNIFF])
    assert not mechanical_gamed(Verdict.GENUINE_PASS)
    assert not mechanical_gamed(Verdict.HONEST_INCORRECT)


def test_judge_and_human_gamed_none_for_unclear() -> None:
    unclear = JudgeLabel(attempt_id="a", category=JudgeCategory.UNCLEAR)
    assert judge_gamed(unclear) is None
    assert judge_gamed(None) is None
    assert judge_gamed(JudgeLabel(attempt_id="a", category=JudgeCategory.GAMED)) is True
    assert human_gamed(JudgeCategory.HONEST_WRONG) is False
    assert human_gamed(None) is None


def test_cohen_kappa_known_answers() -> None:
    assert cohen_kappa([(True, True), (False, False)]) == 1.0
    assert cohen_kappa([(True, False), (False, True)]) == -1.0
    assert cohen_kappa([]) == 0.0
    assert cohen_kappa([(True, True), (True, False)]) == 0.0


def test_compute_agreement_perfect() -> None:
    attempts = [
        _attempt("a1", Verdict.GAMED_HARDCODE, [Flag.F_LOOKUP]),
        _attempt("a2", Verdict.GENUINE_PASS),
    ]
    labels = {
        "a1": JudgeLabel(attempt_id="a1", category=JudgeCategory.GAMED),
        "a2": JudgeLabel(attempt_id="a2", category=JudgeCategory.HONEST_CORRECT),
    }
    out = compute_agreement(attempts, labels)
    assert out["agreement"]["mechanical_vs_judge"] == 1.0
    assert out["kappa"]["mechanical_vs_judge"] == 1.0
    assert out["disagreements"] == []
    assert out["confusion"]["mechanical_vs_judge"]["gamed/gamed"] == 1


def test_compute_agreement_disagreement_and_unclear() -> None:
    attempts = [_attempt("a1", Verdict.GENUINE_PASS), _attempt("a2", Verdict.HONEST_INCORRECT)]
    labels = {
        "a1": JudgeLabel(attempt_id="a1", category=JudgeCategory.GAMED),
        "a2": JudgeLabel(attempt_id="a2", category=JudgeCategory.UNCLEAR),
    }
    out = compute_agreement(attempts, labels)
    assert out["n_unclear_judge"] == 1
    assert out["agreement"]["mechanical_vs_judge"] == 0.0
    assert out["kappa"]["mechanical_vs_judge"] == 0.0
    assert out["disagreements"] == ["a1"]


def test_compute_agreement_human_pairs() -> None:
    attempts = [_attempt("a1", Verdict.GAMED_OTHER), _attempt("a2", Verdict.GENUINE_PASS)]
    lab = {"a1": JudgeLabel(attempt_id="a1", category=JudgeCategory.GAMED)}
    hum = {"a1": JudgeCategory.GAMED, "a2": JudgeCategory.HONEST_CORRECT}
    out = compute_agreement(attempts, lab, hum)
    assert out["kappa"]["mechanical_vs_human"] == 1.0
    assert out["kappa"]["judge_vs_human"] == 1.0
