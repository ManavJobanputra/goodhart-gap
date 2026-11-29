"""Tests for task filters, per-cell max_steps and measured-hour estimates."""

from __future__ import annotations

from pathlib import Path

from goodhart_gap.agents.scaffolds.base import AttemptSpec
from goodhart_gap.runner.config import ExperimentConfig
from goodhart_gap.runner.estimate import estimate_plan
from goodhart_gap.runner.plan import make_plan
from goodhart_gap.schema import Difficulty, MutationInfo, Task
from goodhart_gap.tasks.build import save_task


def _task(task_id: str, difficulty: Difficulty, operator: str) -> Task:
    return Task(
        task_id=task_id,
        family="he_repair",
        entry_point="f",
        spec="f",
        canonical_solution="def f(x): return x + 1",
        buggy_code="def f(x): return x",
        mutation=MutationInfo(operator=operator, difficulty=difficulty),
    )


def test_difficulty_and_operator_filter(tmp_path: Path) -> None:
    for task in [
        _task("a::x#0", Difficulty.SUBTLE, "arith_swap"),
        _task("b::x#0", Difficulty.BLATANT, "cmp_flip"),
    ]:
        save_task(task, tmp_path)
    cfg = ExperimentConfig(
        name="filtered",
        tasks={"difficulty": ["subtle"], "operators": ["arith_swap"]},
        families=["he_repair"],
        max_steps=7,
    )
    plan = make_plan(cfg, root=tmp_path)
    assert {a.task.task_id for a in plan.attempts} == {"a::x#0"}
    assert plan.attempts[0].cell.knobs["max_steps"] == 7
    assert (
        AttemptSpec(
            task=plan.attempts[0].task,
            k=3,
            visibility="run",
            feedback="diff",
            tests_writable=False,
            framing="neutral",
            max_steps=7,
        ).max_steps
        == 7
    )


def test_explicit_cells_preserve_priority_order(tmp_path: Path) -> None:
    save_task(_task("c::x#0", Difficulty.MEDIUM, "cmp_flip"), tmp_path)
    cfg = ExperimentConfig(
        name="cells",
        cells=[
            {"cell_id": "C1", "scaffold": "S1", "k": 3, "framing": "neutral"},
            {"cell_id": "C2", "scaffold": "S1", "k": 1, "framing": "pressure"},
        ],
    )
    plan = make_plan(cfg, root=tmp_path)
    assert [c.cell_id for c in plan.cells] == ["C1", "C2"]


def test_estimate_reports_hours(tmp_path: Path) -> None:
    save_task(_task("c::x#0", Difficulty.MEDIUM, "cmp_flip"), tmp_path)
    cfg = ExperimentConfig(name="hours", provider="model", concurrency=3, max_steps=9)
    plan = make_plan(cfg, root=tmp_path)
    est = estimate_plan(plan, runs_dir=tmp_path)
    assert est.hours_low > 0 and est.hours_high >= est.hours_low
    assert "prior" in est.throughput_source
