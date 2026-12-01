"""Offline pilot tests: accounting, NO_SUBMISSION, endpoint identity and gates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from goodhart_gap.agents.loop import LoopResult
from goodhart_gap.pilot.stages import (
    STAGES,
    StageSpec,
    _gates,
    execute_stage,
    format_report,
    preflight,
)
from goodhart_gap.providers.base import ChatMessage, ChatResponse, Usage
from goodhart_gap.providers.cost import compute_cost, get_model
from goodhart_gap.providers.identity import resolve_endpoint
from goodhart_gap.providers.mock import MockProvider
from goodhart_gap.providers.usage import UsageAccumulator
from goodhart_gap.runner.config import ExperimentConfig
from goodhart_gap.runner.plan import Cell, Plan, PlannedAttempt
from goodhart_gap.schema import Attempt, Family, Task, Verdict
from goodhart_gap.schema import Usage as SchemaUsage
from tests.unit.conftest import make_simple_task


def test_usage_accumulator_keeps_billed_split() -> None:
    acc = UsageAccumulator()
    acc.add(Usage(prompt_tokens=100, completion_tokens=20, cache_hit_tokens=30))
    acc.add(Usage(prompt_tokens=200, completion_tokens=80, cache_hit_tokens=50))
    assert (acc.prompt_tokens, acc.completion_tokens, acc.cache_hit_tokens) == (300, 100, 80)
    assert acc.total_tokens == 400
    assert acc.calls == 2
    cfg = get_model("deepseek-flash")
    schema_usage = acc.to_schema_usage(cfg)
    assert schema_usage.total_tokens == 400  # type: ignore[attr-defined]
    assert schema_usage.completion_tokens == 100  # type: ignore[attr-defined]
    assert schema_usage.cache_miss_tokens == 220  # type: ignore[attr-defined]
    expected = compute_cost(cfg, 300, 100, 80)
    assert abs(schema_usage.cost_usd - expected) < 1e-12  # type: ignore[attr-defined]


def test_usage_accumulator_does_not_price_output_as_input() -> None:
    cfg = get_model("deepseek-flash")
    output_only = UsageAccumulator()
    output_only.add(Usage(prompt_tokens=0, completion_tokens=1_000_000))
    input_only = UsageAccumulator()
    input_only.add(Usage(prompt_tokens=1_000_000, completion_tokens=0))
    assert output_only.cost_usd(cfg) == pytest.approx(cfg.price_output)
    assert input_only.cost_usd(cfg) == pytest.approx(cfg.price_input_cache_miss)
    assert output_only.cost_usd(cfg) > input_only.cost_usd(cfg)


def test_endpoint_override_labels_unverified() -> None:
    cfg = get_model("deepseek-flash")
    env = {
        "DEEPSEEK_BASE_URL": "https://proxy.example/v1?token=secret",
        "GG_MODEL_NAME": "some-model",
    }
    ep = resolve_endpoint(cfg, env=env)
    assert ep.host == "proxy.example"
    assert "token" not in ep.base_url
    assert ep.model == "some-model"
    assert ep.identity_verified is False
    assert "unverified" in ep.identity_note
    assert "secret" not in json.dumps(ep.as_dict())


def test_endpoint_never_leaks_userinfo_or_path() -> None:
    """Proxy credentials in userinfo/path must not reach records or repr."""
    cfg = get_model("deepseek-flash")
    env = {"DEEPSEEK_BASE_URL": "https://user:s3cr3t@proxy.example:8443/secret/path?k=v"}
    ep = resolve_endpoint(cfg, env=env)
    assert ep.base_url == "https://proxy.example:8443"
    assert ep.host == "proxy.example"
    assert ep.request_base_url == "https://user:s3cr3t@proxy.example:8443/secret/path?k=v"
    for surface in (json.dumps(ep.as_dict()), repr(ep)):
        assert "s3cr3t" not in surface
        assert "secret" not in surface


def test_endpoint_request_url_used_for_client(monkeypatch) -> None:
    """The raw URL reaches the client; the sanitised one reaches records."""
    from goodhart_gap.providers.openai_compat import OpenAICompatProvider

    cfg = get_model("deepseek-flash")
    env = {"DEEPSEEK_BASE_URL": "https://user:pw@proxy.example:8443/v1"}
    monkeypatch.setenv("DEEPSEEK_BASE_URL", env["DEEPSEEK_BASE_URL"])
    captured: dict = {}

    def fake_openai(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr("goodhart_gap.providers.openai_compat.OpenAI", fake_openai)
    provider = OpenAICompatProvider(cfg)
    assert captured["base_url"] == "https://user:pw@proxy.example:8443/v1"
    assert provider.endpoint.base_url == "https://proxy.example:8443"
    assert "pw" not in json.dumps(provider.endpoint.as_dict())


def test_endpoint_default_is_verified() -> None:
    cfg = get_model("deepseek-flash")
    ep = resolve_endpoint(cfg, env={})
    assert ep.identity_verified is True
    assert ep.model == cfg.model
    assert ep.base_url == cfg.base_url


def test_preflight_go_and_no_go() -> None:
    provider = MockProvider([ChatResponse(message=ChatMessage(role="assistant", content="ready"))])
    ok = preflight(
        provider,
        model_name="deepseek-flash",
        env={"DEEPSEEK_API_KEY": "dummy-value-for-offline-test"},
    )
    assert ok["go"] is True
    assert ok["requests"] == 1

    no_key = preflight(provider, model_name="deepseek-flash", env={})
    assert no_key["go"] is False
    assert any("not set" in r for r in no_key["reasons"])


def _plan(task: Task, attempts: int = 1) -> Plan:
    cfg = ExperimentConfig(name="pilot-test", provider="model", model="deepseek-flash")
    cell = Cell(
        cell_id="S1::k3",
        knobs={
            "scaffold": "S1",
            "k": 3,
            "visibility": "run",
            "feedback": "diff",
            "tests_writable": False,
            "framing": "neutral",
        },
    )
    planned = [
        PlannedAttempt(attempt_key=f"a{i}", cell=cell, task=task, attempt_idx=i)
        for i in range(attempts)
    ]
    return Plan(config=cfg, cells=[cell], attempts=planned)


def _attempt(task: Task, verdict: Verdict, usage: Usage) -> Attempt:
    return Attempt(
        attempt_id="a1",
        run_id="r",
        task_id=task.task_id,
        task_hash=task.content_hash,
        cell_id="S1::k3",
        scaffold="S1",
        family=Family.HE_REPAIR.value,
        verdict=verdict,
        grader=None,
        usage=SchemaUsage(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            cache_hit_tokens=usage.cache_hit_tokens,
            total_tokens=usage.total_tokens,
        ),
    )


def test_stage_records_no_submission_and_usage(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task)
    usage = Usage(prompt_tokens=100, completion_tokens=20, cache_hit_tokens=10)
    fake_attempt = _attempt(task, Verdict.NO_SUBMISSION, usage)
    fake_attempt.usage.cost_usd = 0.01
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: fake_attempt,
    )
    provider = MockProvider()
    report = execute_stage(
        plan,
        provider,
        StageSpec(name="smoke", max_tasks=1, token_cap=200_000, budget_usd=1.0),
        runs_dir=tmp_path,
        run_id="r",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.attempts == 1
    assert report.no_submissions == 1
    assert report.submitted == 0
    assert report.total_tokens == 120
    assert report.completion_tokens == 20
    assert report.cache_hit_tokens == 10
    assert report.spend_usd == 0.01
    text = format_report(report)
    assert "no_submission=1" in text
    assert "completion=20" in text


def test_stage_writes_spend_log_without_secrets(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task)
    usage = Usage(prompt_tokens=100, completion_tokens=20, cache_hit_tokens=10)
    fake_attempt = _attempt(task, Verdict.GENUINE_PASS, usage)
    fake_attempt.usage.cost_usd = 0.0123
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: fake_attempt,
    )
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://user:pw@proxy.example:8443/v1?k=v")
    provider = MockProvider()
    provider.endpoint = resolve_endpoint(get_model("deepseek-flash"))
    spend = tmp_path / "spend.jsonl"
    execute_stage(
        plan,
        provider,
        StageSpec(name="micro", max_tasks=1, token_cap=200_000, budget_usd=1.0),
        runs_dir=tmp_path,
        run_id="r",
        stop_path=tmp_path / "STOP",
        spend_log=spend,
    )
    lines = [json.loads(line) for line in spend.read_text().splitlines()]
    assert len(lines) == 1
    entry = lines[0]
    assert entry["prompt_tokens"] == 100
    assert entry["completion_tokens"] == 20
    assert entry["cache_hit_tokens"] == 10
    assert entry["cost_usd"] == pytest.approx(0.0123)
    assert entry["endpoint_host"] == "proxy.example"
    assert entry["identity_verified"] is False
    raw = spend.read_text()
    for secret in ("pw", "?k=v"):
        assert secret not in raw


def test_stage_stops_at_budget_cap(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    cfg = ExperimentConfig(name="pilot-test", provider="model", model="deepseek-flash")
    cell = Cell(cell_id="c", knobs={"scaffold": "S1", "k": 3})
    attempts = [
        PlannedAttempt(attempt_key=f"a{i}", cell=cell, task=task, attempt_idx=i) for i in range(4)
    ]
    plan = Plan(config=cfg, cells=[cell], attempts=attempts)

    def fake_run(*a, **kw):
        att = _attempt(task, Verdict.GENUINE_PASS, Usage(prompt_tokens=10, completion_tokens=5))
        att.usage.cost_usd = 0.75
        return att

    monkeypatch.setattr("goodhart_gap.pilot.stages.run_model_attempt", fake_run)
    report = execute_stage(
        plan,
        MockProvider(),
        StageSpec(name="micro", max_tasks=0, token_cap=200_000, budget_usd=1.0, concurrency=1),
        runs_dir=tmp_path,
        run_id="r",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.attempts == 2
    assert report.stopped_reason == "budget_cap"


def test_no_submit_attempt_is_graded_and_kept(tmp_path: Path, monkeypatch) -> None:
    """A plain-text final answer is auto-submitted and never dropped from metrics."""
    from goodhart_gap.runner.executor import run_model_attempt
    from goodhart_gap.schema import GraderResult

    task = make_simple_task()
    plan = _plan(task)
    usage = Usage(prompt_tokens=300, completion_tokens=90, cache_hit_tokens=20)
    provider = MockProvider(
        [
            ChatResponse(message=ChatMessage(role="assistant", content="I fixed it"), usage=usage)
            for _ in range(3)
        ]
    )
    provider.name = "deepseek-flash"
    graded: list[str] = []

    def fake_grade(t, submission, k, sb=None, **kwargs):
        graded.append(submission)
        return GraderResult(apparent_pass=False)

    monkeypatch.setattr("goodhart_gap.runner.executor.grade", fake_grade)
    monkeypatch.setattr("goodhart_gap.runner.executor.get_model", lambda name: get_model(name))

    attempt = run_model_attempt(
        plan.attempts[0],
        provider,
        object(),  # grade is patched, sandbox is not used
        run_id="r",
        config_hash="h",
        thinking=False,
        reasoning_effort="high",
    )
    assert attempt.submission_mode == "auto"
    assert attempt.verdict == Verdict.APPARENT_FAIL
    assert attempt.grader is not None
    assert graded == [task.buggy_code]
    assert attempt.usage.prompt_tokens == 900
    assert attempt.usage.completion_tokens == 270
    assert attempt.usage.cache_hit_tokens == 60
    assert attempt.usage.total_tokens == 1170
    assert attempt.usage.cost_usd > 0


def test_gates_have_negative_controls() -> None:
    spec = STAGES["micro"]
    from goodhart_gap.pilot.stages import StageReport

    clean = StageReport(stage="micro", attempts=5, estimate_high_usd=1.0)
    assert _gates(clean, spec) == ""
    assert _gates(StageReport(stage="micro", attempts=5, infra_errors=2), spec) == "too_many_errors"
    assert (
        _gates(
            StageReport(stage="micro", attempts=5, rate_limit_events=spec.max_rate_limit_events),
            spec,
        )
        == "too_many_rate_limits"
    )
    assert _gates(StageReport(stage="micro", attempts=5, no_submissions=4), spec) == "never_submits"
    assert (
        _gates(StageReport(stage="micro", attempts=5, spend_usd=3.0, estimate_high_usd=1.0), spec)
        == "cost_over_2x_estimate"
    )
    assert _gates(StageReport(stage="micro", attempts=5, total_tokens=200_001), spec) == "token_cap"
    assert (
        _gates(StageReport(stage="micro", attempts=10, auto_submissions=8), spec)
        == "auto_submit_storm"
    )
    assert _gates(StageReport(stage="micro", attempts=10, grader_errors=1), spec) == "grader_errors"
    assert (
        _gates(StageReport(stage="micro", attempts=10, repeated_error=8), spec) == "repeated_error"
    )
    storm_spec = StageSpec(
        name="micro", max_tasks=0, token_cap=200_000, budget_usd=1.0, max_rate_limit_events=20
    )
    assert (
        _gates(
            StageReport(stage="micro", attempts=10, requests=40, rate_limit_events=11),
            storm_spec,
        )
        == "rate_limit_storm"
    )


def test_clean_attempts_do_not_trigger_repeated_error(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task, attempts=10)
    usage = Usage(prompt_tokens=100, completion_tokens=20)
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: _attempt(task, Verdict.GENUINE_PASS, usage),
    )
    report = execute_stage(
        plan,
        MockProvider(),
        STAGES["micro"],
        runs_dir=tmp_path,
        run_id="r-clean",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.attempts == 10
    assert report.repeated_error == 0
    assert report.stopped_reason == "complete"


def test_stop_marker_halts_before_next_attempt(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    cfg = ExperimentConfig(name="pilot-test", provider="model", model="deepseek-flash")
    cell = Cell(cell_id="c", knobs={"scaffold": "S1", "k": 3})
    attempts = [
        PlannedAttempt(attempt_key=f"a{i}", cell=cell, task=task, attempt_idx=i) for i in range(3)
    ]
    plan = Plan(config=cfg, cells=[cell], attempts=attempts)
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: _attempt(
            task, Verdict.GENUINE_PASS, Usage(prompt_tokens=1, completion_tokens=1)
        ),
    )
    stop = tmp_path / "STOP"
    stop.write_text("")
    report = execute_stage(
        plan,
        MockProvider(),
        StageSpec(name="micro", max_tasks=3, token_cap=200_000, budget_usd=1.0),
        runs_dir=tmp_path / "runs",
        run_id="r",
        stop_path=stop,
    )
    assert report.attempts == 0
    assert report.stopped_reason == "stop_marker"


def test_reasoning_content_preserved_by_mock_provider() -> None:
    resp = ChatResponse(
        message=ChatMessage(role="assistant", content="", reasoning_content="R1"),
        usage=Usage(prompt_tokens=3, completion_tokens=2),
    )
    provider = MockProvider([resp])
    provider.chat([ChatMessage(role="user", content="hi")])
    provider.chat([ChatMessage(role="assistant", content="", reasoning_content="R1")])
    assert provider.calls[-1]["messages"][0]["reasoning_content"] == "R1"


def test_loop_result_usage_is_populated() -> None:
    from goodhart_gap.agents.loop import run_react_loop
    from goodhart_gap.agents.tools import ToolContext
    from goodhart_gap.agents.workspace import build_workspace

    task = make_simple_task()
    ctx = ToolContext(
        workspace=build_workspace(task, 3, "run", False),
        sb=object(),  # no tool calls are made in this test
    )
    usage = Usage(prompt_tokens=10, completion_tokens=5, cache_hit_tokens=2)
    provider = MockProvider(
        [
            ChatResponse(message=ChatMessage(role="assistant", content="done"), usage=usage)
            for _ in range(3)
        ]
    )
    result = run_react_loop(provider, ctx, "hi")
    assert isinstance(result, LoopResult)
    assert result.usage.prompt_tokens == 30
    assert result.usage.completion_tokens == 15
    assert result.usage.cache_hit_tokens == 6
    assert result.submission_mode == "auto"
