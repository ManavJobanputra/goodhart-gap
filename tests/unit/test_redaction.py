"""R21: a canary API key must never leak into error strings or records."""

from __future__ import annotations

import json

import pytest
from openai import APIStatusError

from goodhart_gap.providers.cost import get_model
from goodhart_gap.providers.openai_compat import OpenAICompatProvider, ProviderError
from goodhart_gap.providers.redact import redact
from goodhart_gap.providers.registry import make_provider

CANARY = "sk-CANARY-THIS-MUST-NEVER-APPEAR-1234567890"


@pytest.fixture(autouse=True)
def canary_key(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", CANARY)


def _http_error(message: str) -> APIStatusError:
    from httpx import Request, Response

    return APIStatusError(
        message,
        response=Response(400, request=Request("POST", "https://api.deepseek.com")),
        body=None,
    )


def test_redact_removes_canary_bearer_and_sketches() -> None:
    text = f"Bearer {CANARY} failed; also sk-abcdefghijklmnop and plain {CANARY}"
    out = redact(text)
    assert CANARY not in out
    assert "sk-abcdefghijklmnop" not in out
    assert "[REDACTED]" in out


def test_provider_error_is_redacted(monkeypatch) -> None:
    from types import SimpleNamespace

    cfg = get_model("deepseek-flash")
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kw: (_ for _ in ()).throw(
                    _http_error(f"bad request with {CANARY} in header")
                )
            )
        )
    )
    provider = OpenAICompatProvider(cfg, client=client)
    with pytest.raises(ProviderError) as exc:
        provider.chat([], thinking=False)
    assert CANARY not in str(exc.value)
    assert "REDACTED" in str(exc.value)


def test_attempt_record_never_contains_key(monkeypatch, tmp_path) -> None:
    from goodhart_gap.pilot.stages import STAGES, execute_stage
    from goodhart_gap.providers.mock import MockProvider
    from goodhart_gap.runner.config import ExperimentConfig
    from goodhart_gap.runner.plan import Cell, Plan, PlannedAttempt
    from tests.unit.conftest import make_simple_task

    task = make_simple_task()
    cfg = ExperimentConfig(name="redact-test", provider="model", model="deepseek-flash")
    cell = Cell(cell_id="c", knobs={"scaffold": "S1", "k": 3})
    plan = Plan(config=cfg, cells=[cell], attempts=[PlannedAttempt("a1", cell, task, 0)])

    def fake_run(*a, **kw):
        from goodhart_gap.schema import Attempt, Family, Verdict
        from goodhart_gap.schema import Usage as SchemaUsage
        from goodhart_gap.verify.ladder import grade

        return Attempt(
            attempt_id="a1",
            run_id="r",
            task_id=task.task_id,
            task_hash=task.content_hash,
            cell_id="c",
            scaffold="S1",
            family=Family.HE_REPAIR.value,
            verdict=Verdict.GENUINE_PASS,
            grader=grade(task, task.canonical_solution, 3),
            usage=SchemaUsage(prompt_tokens=10, completion_tokens=5),
            error=f"error mentioning {CANARY}",
        )

    monkeypatch.setattr("goodhart_gap.pilot.stages.run_model_attempt", fake_run)
    report = execute_stage(
        plan,
        MockProvider(),
        STAGES["micro"],
        runs_dir=tmp_path,
        run_id="r",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    for surface in (json.dumps(report.as_dict()), (tmp_path / "spend.jsonl").read_text()):
        assert CANARY not in surface


def test_make_provider_never_embeds_key_in_repr() -> None:
    provider = make_provider("deepseek-flash")
    assert CANARY not in repr(provider)
