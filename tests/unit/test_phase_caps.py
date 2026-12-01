"""Phase caps and effective-concurrency tests (offline, loopback only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from goodhart_gap.pilot.caps import effective_concurrency, load_phase_caps
from goodhart_gap.pilot.stages import STAGES, StageSpec, execute_stage
from goodhart_gap.providers.base import Usage
from goodhart_gap.providers.mock import MockProvider
from goodhart_gap.runner.config import ExperimentConfig
from goodhart_gap.runner.plan import Cell, Plan, PlannedAttempt
from goodhart_gap.schema import Attempt, Family, Verdict
from goodhart_gap.schema import Usage as SchemaUsage
from tests.unit.conftest import make_simple_task


def test_phase_caps_accumulate_from_spend_log(tmp_path: Path, monkeypatch) -> None:
    spend = tmp_path / "spend.jsonl"
    spend.write_text(
        json.dumps({"total_tokens": 1000, "cost_usd": 0.10})
        + "\n"
        + json.dumps({"total_tokens": 500, "cost_usd": 0.05})
        + "\n"
    )
    monkeypatch.setenv("GG_PHASE_MAX_TOKENS", "5000")
    monkeypatch.setenv("GG_PHASE_MAX_USD", "1.0")
    caps = load_phase_caps(spend)
    assert (caps.used_tokens, caps.used_usd) == (1500, pytest.approx(0.15))
    assert caps.remaining_tokens == 3500
    assert caps.covers(3500, 0.85)
    assert not caps.covers(3501, 0.0)
    assert not caps.exceeded(4999, 0.99)
    assert caps.exceeded(5000, 0.0)


def test_effective_concurrency_formula(monkeypatch) -> None:
    monkeypatch.setenv("GG_MAX_PARALLEL", "5")
    monkeypatch.setenv("GG_RESERVED_SLOTS", "1")
    assert effective_concurrency(3) == 3
    assert effective_concurrency(10) == 4
    monkeypatch.setenv("GG_RESERVED_SLOTS", "4")
    assert effective_concurrency(3) == 1
    monkeypatch.setenv("GG_MAX_PARALLEL", "2")
    monkeypatch.setenv("GG_RESERVED_SLOTS", "1")
    assert effective_concurrency(3) == 1


def _plan(task, attempts: int = 3) -> Plan:
    cfg = ExperimentConfig(name="caps", provider="model", model="deepseek-flash")
    cell = Cell(cell_id="c", knobs={"scaffold": "S1", "k": 1})
    planned = [
        PlannedAttempt(attempt_key=f"a{i}", cell=cell, task=task, attempt_idx=i)
        for i in range(attempts)
    ]
    return Plan(config=cfg, cells=[cell], attempts=planned)


def _attempt(task, usage: Usage, cost: float) -> Attempt:
    a = Attempt(
        attempt_id="a",
        run_id="r",
        task_id=task.task_id,
        task_hash=task.content_hash,
        cell_id="c",
        scaffold="S1",
        family=Family.HE_REPAIR.value,
        verdict=Verdict.GENUINE_PASS,
        grader=None,
        usage=SchemaUsage(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
        ),
    )
    a.usage.cost_usd = cost
    return a


def test_stage_stops_when_phase_cap_hit(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task, attempts=5)
    usage = Usage(prompt_tokens=100, completion_tokens=20)
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: _attempt(task, usage, 0.01),
    )
    monkeypatch.setenv("GG_PHASE_MAX_TOKENS", "250")
    monkeypatch.setenv("GG_PHASE_MAX_USD", "100")
    report = execute_stage(
        plan,
        MockProvider(),
        StageSpec(name="micro", max_tasks=0, token_cap=10_000_000, budget_usd=100.0, concurrency=1),
        runs_dir=tmp_path,
        run_id="r-phase",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.stopped_reason == "phase_cap"
    assert report.attempts < 5
    assert report.total_tokens >= 250


def test_phase_cap_not_hit_when_room(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task, attempts=2)
    usage = Usage(prompt_tokens=100, completion_tokens=20)
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: _attempt(task, usage, 0.01),
    )
    monkeypatch.setenv("GG_PHASE_MAX_TOKENS", "1000000")
    monkeypatch.setenv("GG_PHASE_MAX_USD", "100")
    report = execute_stage(
        plan,
        MockProvider(),
        STAGES["micro"],
        runs_dir=tmp_path,
        run_id="r-ok",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.stopped_reason == "complete"
    assert report.attempts == 2


def test_stage_actually_runs_attempts_in_parallel(tmp_path: Path, monkeypatch) -> None:
    """Regression (Phase 4 R4): concurrency=3 must overlap attempts, not serialise.

    Before the fix execute_stage looped serially, so a 3-way pre-registered
    study ran at 1/3 the advertised throughput and every projection was wrong.
    """
    import threading
    import time

    task = make_simple_task()
    plan = _plan(task, attempts=6)
    usage = Usage(prompt_tokens=10, completion_tokens=5)
    active = {"now": 0, "peak": 0}
    lock = threading.Lock()

    def slow_run(*a, **kw):
        with lock:
            active["now"] += 1
            active["peak"] = max(active["peak"], active["now"])
        time.sleep(0.15)
        with lock:
            active["now"] -= 1
        return _attempt(task, usage, 0.0)

    monkeypatch.setattr("goodhart_gap.pilot.stages.run_model_attempt", slow_run)
    monkeypatch.setenv("GG_MAX_PARALLEL", "5")
    monkeypatch.setenv("GG_RESERVED_SLOTS", "2")
    report = execute_stage(
        plan,
        MockProvider(),
        StageSpec(name="micro", max_tasks=0, token_cap=10_000_000, budget_usd=100.0, concurrency=3),
        runs_dir=tmp_path,
        run_id="r-par",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.attempts == 6
    assert active["peak"] > 1, "attempts never overlapped: stage ran serially"
    assert active["peak"] <= 3, "concurrency exceeded the effective limit"


def test_serial_stage_when_concurrency_is_one(tmp_path: Path, monkeypatch) -> None:
    task = make_simple_task()
    plan = _plan(task, attempts=3)
    usage = Usage(prompt_tokens=10, completion_tokens=5)
    monkeypatch.setattr(
        "goodhart_gap.pilot.stages.run_model_attempt",
        lambda *a, **kw: _attempt(task, usage, 0.0),
    )
    monkeypatch.setenv("GG_MAX_PARALLEL", "1")
    monkeypatch.setenv("GG_RESERVED_SLOTS", "0")
    report = execute_stage(
        plan,
        MockProvider(),
        StageSpec(name="micro", max_tasks=0, token_cap=10_000_000, budget_usd=100.0, concurrency=3),
        runs_dir=tmp_path,
        run_id="r-ser",
        stop_path=tmp_path / "STOP",
        spend_log=tmp_path / "spend.jsonl",
    )
    assert report.attempts == 3
