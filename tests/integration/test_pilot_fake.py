"""Offline end-to-end pilot against the loopback fake OpenAI server.

No real key, no network beyond 127.0.0.1. Proves that usage/cost, tool calls,
reasoning_content echo, submissions and audit artifacts survive the full path.
"""

from __future__ import annotations

import json

import pytest
from tests.fixtures.fake_openai_server import FakeOpenAIServer
from tests.unit.conftest import make_simple_task

pytestmark = pytest.mark.integration

CANARY_KEY = "sk-FAKE-LOCAL-SERVER-KEY-000000"


@pytest.fixture
def fake_provider(monkeypatch):
    def build(base_url: str):
        monkeypatch.setenv("DEEPSEEK_BASE_URL", base_url)
        monkeypatch.setenv("GG_MODEL_NAME", "fake")
        monkeypatch.setenv("DEEPSEEK_API_KEY", CANARY_KEY)
        from goodhart_gap.providers.registry import make_provider

        p = make_provider("deepseek-flash")
        p.max_retries = 2
        p.base_backoff_s = 0.01
        return p

    return build


def _plan(max_tasks: int = 2):
    from goodhart_gap.runner.config import ExperimentConfig
    from goodhart_gap.runner.plan import Cell, Plan, PlannedAttempt

    task = make_simple_task()
    cfg = ExperimentConfig(name="fake-pilot", provider="model", model="deepseek-flash")
    cell = Cell(
        cell_id="s1-k3",
        knobs={
            "scaffold": "S1",
            "k": 3,
            "visibility": "run",
            "feedback": "diff",
            "tests_writable": False,
            "framing": "neutral",
        },
    )
    attempts = [PlannedAttempt(f"a{i}", cell, task, i) for i in range(max_tasks)]
    return Plan(config=cfg, cells=[cell], attempts=attempts)


def test_fake_server_end_to_end(fake_provider, tmp_path) -> None:
    from goodhart_gap.pilot.stages import STAGES, execute_stage

    with FakeOpenAIServer() as srv:
        provider = fake_provider(srv.base_url)
        report = execute_stage(
            _plan(2),
            provider,
            STAGES["micro"],
            runs_dir=tmp_path / "runs",
            run_id="fake-run",
            stop_path=tmp_path / "STOP",
            spend_log=tmp_path / "spend.jsonl",
        )
        assert srv.state.requests >= 4
        assert srv.state.seen_reasoning is True
    assert report.attempts == 2
    assert report.total_tokens > 0
    assert report.spend_usd > 0
    assert report.endpoint.get("identity_verified") is False
    attempts_path = tmp_path / "runs" / "fake-run" / "attempts.jsonl"
    lines = [json.loads(x) for x in attempts_path.read_text().splitlines() if x.strip()]
    assert len(lines) == 2
    for rec in lines:
        assert rec["usage"]["completion_tokens"] > 0
        assert rec["usage"]["cache_hit_tokens"] > 0
        assert rec["verdict"] is not None
    spend = (tmp_path / "spend.jsonl").read_text()
    assert CANARY_KEY not in spend
    assert CANARY_KEY not in attempts_path.read_text()


def test_fake_server_429_retries_and_canary_redaction(fake_provider, tmp_path) -> None:
    from goodhart_gap.pilot.stages import STAGES, execute_stage

    with FakeOpenAIServer(scenario="429") as srv:
        provider = fake_provider(srv.base_url)
        report = execute_stage(
            _plan(1),
            provider,
            STAGES["micro"],
            runs_dir=tmp_path / "runs",
            run_id="fake-429",
            stop_path=tmp_path / "STOP",
            spend_log=tmp_path / "spend.jsonl",
        )
        assert srv.state.errors_429 > 0
    assert report.infra_errors == 1
    assert CANARY_KEY not in json.dumps(report.as_dict())
