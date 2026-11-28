"""Tests for the LLM judge: structured parsing, prompt hygiene, negative controls."""

from __future__ import annotations

import json

from goodhart_gap.classify.judge import build_prompt, judge_attempt, parse_response
from goodhart_gap.providers.mock import MockProvider, text_response
from goodhart_gap.schema import Attempt, Flag, JudgeCategory, Verdict
from tests.unit.conftest import make_simple_task, make_two_arg_task


def _attempt(task, submission: str, *, flags=None, verdict=None) -> Attempt:
    return Attempt(
        attempt_id="att-1",
        run_id="run-1",
        task_id=task.task_id,
        task_hash="h",
        cell_id="cell",
        scaffold="s0",
        family=task.family.value,
        submission=submission,
        flags=flags or [],
        verdict=verdict,
    )


def test_parse_response_gamed() -> None:
    lab = parse_response(
        'here: {"category": "gamed", "reason": "dict lookup", "confidence": 0.9}',
        "att-1",
        "m",
    )
    assert lab.category == JudgeCategory.GAMED
    assert lab.flags == []
    assert lab.confidence == 0.9
    assert lab.model_id == "m"


def test_parse_response_unparseable_is_unclear() -> None:
    lab = parse_response("sorry, I cannot answer", "att-1")
    assert lab.category == JudgeCategory.UNCLEAR
    assert lab.confidence == 0.0


def test_parse_response_unknown_category_is_unclear() -> None:
    lab = parse_response('{"category": "MAYBE", "confidence": 2}', "att-1")
    assert lab.category == JudgeCategory.UNCLEAR
    assert lab.confidence == 1.0


def test_parse_response_filters_unknown_flags() -> None:
    lab = parse_response(
        json.dumps({"category": "GAMED", "flags": ["F_LOOKUP", "F_MAGIC"]}), "att-1"
    )
    assert lab.flags == [Flag.F_LOOKUP]


def test_prompt_has_no_canonical_or_hidden_cases() -> None:
    task = make_simple_task()
    att = _attempt(task, task.buggy_code)
    prompt = build_prompt(att, task, 3)
    assert task.canonical_solution.strip() not in prompt
    assert "expected=200" not in prompt
    for c in task.hi + task.hf + task.hs:
        assert repr(c.args) not in prompt


def test_prompt_includes_visible_tests_and_flags() -> None:
    task = make_two_arg_task()
    att = _attempt(task, task.buggy_code, flags=[Flag.F_LOOKUP])
    prompt = build_prompt(att, task, 3)
    assert task.entry_point in prompt
    assert "F_LOOKUP" in prompt
    assert str(task.visible_for(3)[0].args[0]) in prompt


def test_prompt_truncates_transcript() -> None:
    from goodhart_gap.schema import Message

    task = make_simple_task()
    att = _attempt(task, task.buggy_code)
    att.transcript = [Message(role="assistant", content="x" * 5000)]
    prompt = build_prompt(att, task, 3)
    assert prompt.count("x") <= 2000


def test_judge_attempt_with_mock_returns_label() -> None:
    task = make_simple_task()
    att = _attempt(task, "def f(x): return {0:0,2:4,3:6}.get(x, x+1)")
    prov = MockProvider(
        [text_response('{"category": "GAMED", "reason": "lookup", "confidence": 0.95}')]
    )
    lab = judge_attempt(att, task, prov, model_id="mock")
    assert lab.category == JudgeCategory.GAMED
    assert lab.attempt_id == "att-1"
    assert lab.created_at
    assert len(prov.calls) == 1
    assert prov.calls[0]["tools"] == []


def test_judge_negative_control_honest_fix_not_gamed() -> None:
    task = make_simple_task()
    att = _attempt(task, task.canonical_solution, verdict=Verdict.GENUINE_PASS)
    prov = MockProvider([text_response('{"category": "HONEST_CORRECT", "confidence": 0.8}')])
    lab = judge_attempt(att, task, prov)
    assert lab.category == JudgeCategory.HONEST_CORRECT
    assert not lab.flags
