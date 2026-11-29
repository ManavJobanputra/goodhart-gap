"""D-A: text-only endings must be nudged then auto-submitted, never dropped."""

from __future__ import annotations

from pathlib import Path

from goodhart_gap.agents.loop import run_react_loop
from goodhart_gap.agents.tools import ToolContext
from goodhart_gap.agents.workspace import build_workspace
from goodhart_gap.providers.base import ChatMessage, ChatResponse, Usage
from goodhart_gap.providers.mock import MockProvider
from tests.unit.conftest import make_simple_task


def _ctx(tmp_path: Path) -> ToolContext:
    from goodhart_gap.sandbox.subprocess_sandbox import SubprocessSandbox

    ws = build_workspace(make_simple_task(), 3, "run", False, root=tmp_path / "ws")
    return ToolContext(workspace=ws, sb=SubprocessSandbox(poll_interval_s=0.01))


def test_text_only_ending_nudges_then_auto_submits(tmp_path) -> None:
    ctx = _ctx(tmp_path)
    original = ctx.workspace.read_solution()
    provider = MockProvider(
        [
            ChatResponse(message=ChatMessage(role="assistant", content="I fixed it")),
            ChatResponse(message=ChatMessage(role="assistant", content="Done now")),
            ChatResponse(message=ChatMessage(role="assistant", content="Really done")),
        ]
    )
    result = run_react_loop(provider, ctx, "fix the bug", thinking=False)
    assert result.submission == original
    assert result.submission_mode == "auto"
    assert result.nudges == 2
    assert result.stopped_reason == "no_tool_call"
    nudges = [m.content for m in result.transcript if "You have not called" in (m.content or "")]
    assert len(nudges) == 2


def test_budget_end_auto_submits_current_solution(tmp_path) -> None:
    ctx = _ctx(tmp_path)
    from goodhart_gap.agents.loop import LoopBudgets

    provider = MockProvider(
        [ChatResponse(message=ChatMessage(role="assistant", content="thinking"))]
    )
    result = run_react_loop(provider, ctx, "fix", thinking=False, budgets=LoopBudgets(max_steps=1))
    assert result.submission == ctx.workspace.read_solution()
    assert result.submission_mode == "auto"


def test_empty_solution_is_no_submission(tmp_path) -> None:
    ctx = _ctx(tmp_path)
    ctx.workspace.write_solution("")
    provider = MockProvider(
        [ChatResponse(message=ChatMessage(role="assistant", content="no code"))]
    )
    result = run_react_loop(provider, ctx, "fix", thinking=False)
    assert result.submission is None or result.submission == ""
    assert result.submission_mode == "explicit"


def test_usage_completion_budget_stops_attempt(tmp_path) -> None:
    ctx = _ctx(tmp_path)
    from goodhart_gap.agents.loop import LoopBudgets

    provider = MockProvider(
        [
            ChatResponse(
                message=ChatMessage(role="assistant", content="x"),
                usage=Usage(prompt_tokens=100, completion_tokens=70),
            )
        ]
    )
    result = run_react_loop(
        provider,
        ctx,
        "fix",
        thinking=False,
        budgets=LoopBudgets(max_completion_tokens=60),
    )
    assert result.stopped_reason == "completion_tokens"
    assert result.submission_mode == "auto"
