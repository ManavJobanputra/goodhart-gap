"""Tests for isolation status and the live-run refusal gate."""

from __future__ import annotations

import pytest

from goodhart_gap.runner.config import ExperimentConfig
from goodhart_gap.runner.plan import Cell, Plan, PlannedAttempt
from goodhart_gap.runner.run import execute_plan
from goodhart_gap.sandbox.isolation_status import isolation_status
from tests.unit.conftest import make_simple_task


def test_isolation_status_values(monkeypatch) -> None:
    from goodhart_gap.sandbox import profile_macos

    monkeypatch.setattr(profile_macos, "sandbox_exec_available", lambda: True)
    monkeypatch.delenv("GG_ALLOW_UNSAFE_SANDBOX", raising=False)
    assert isolation_status() == "ENFORCED"

    monkeypatch.setattr(profile_macos, "sandbox_exec_available", lambda: False)
    monkeypatch.setenv("GG_ALLOW_UNSAFE_SANDBOX", "1")
    assert isolation_status() == "UNSAFE_OVERRIDE"

    monkeypatch.delenv("GG_ALLOW_UNSAFE_SANDBOX", raising=False)
    assert isolation_status() == "UNAVAILABLE"


def test_live_run_refuses_without_isolation(monkeypatch, tmp_path) -> None:
    from goodhart_gap.sandbox import isolation_status as module

    monkeypatch.setattr(module, "isolation_status", lambda: "UNAVAILABLE")
    task = make_simple_task()
    cfg = ExperimentConfig(name="live-refusal", provider="model", model="deepseek-flash")
    cell = Cell(cell_id="c", knobs={"scaffold": "S1", "k": 3})
    plan = Plan(config=cfg, cells=[cell], attempts=[PlannedAttempt("a1", cell, task, 0)])
    with pytest.raises(RuntimeError, match="isolation"):
        execute_plan(plan, run_id="r", runs_dir=tmp_path)
