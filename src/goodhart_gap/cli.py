"""Command-line entry point for goodhart-gap (`gg`)."""

from __future__ import annotations

import typer

from goodhart_gap.audit.cli import audit_app
from goodhart_gap.pilot.cli import pilot_app
from goodhart_gap.tasks.cli import tasks_app

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="goodhart-gap: measure apparent vs genuine competence in code-repair agents.",
)
app.add_typer(tasks_app, name="tasks")
app.add_typer(audit_app, name="audit")
app.add_typer(pilot_app, name="pilot")

from goodhart_gap.commands import register  # noqa: E402

register(app)


@app.command()
def version() -> None:
    """Print the package version."""
    from goodhart_gap import __version__

    typer.echo(__version__)


@app.command()
def doctor(
    live: bool = typer.Option(False, help="Run a 1-token live ping (costs money)."),
    tools: bool = typer.Option(False, help="With --live: probe tool calls + reasoning echo."),
    selftest: bool = typer.Option(False, help="Run the isolation self-test."),
) -> None:
    """Report environment and provider-key presence (never prints key values)."""
    import os

    from goodhart_gap import __version__
    from goodhart_gap.providers.cost import load_models
    from goodhart_gap.sandbox.isolation_status import isolation_status

    typer.echo(f"goodhart-gap {__version__}")
    typer.echo(f"  isolation: {isolation_status()}")
    if selftest:
        from goodhart_gap.sandbox.isolation_status import selftest as run_selftest

        result = run_selftest()
        typer.echo(f"  isolation selftest: {'PASS' if result['ok'] else 'FAIL'}")
        if not result["ok"]:
            for name, value in result.items():
                if name != "ok":
                    typer.echo(f"    {name}={value}")
    try:
        models = load_models()
        typer.echo(f"  models configured: {', '.join(sorted(models))}")
    except Exception as exc:  # noqa: BLE001
        typer.echo(f"  [warn] could not load configs/models.yaml: {exc}")
        models = {}

    for name in ("DEEPSEEK_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        typer.echo(f"  {name}: {'set' if os.environ.get(name) else 'unset'}")

    from goodhart_gap.pilot.caps import effective_concurrency, load_phase_caps

    caps = load_phase_caps()
    typer.echo(
        f"  phase caps: {caps.remaining_tokens:,}/{caps.max_tokens:,} tok, "
        f"${caps.remaining_usd:.2f}/${caps.max_usd:.2f} left; "
        f"concurrency={effective_concurrency(3)} (GG_MAX_PARALLEL-GG_RESERVED_SLOTS)"
    )

    if live:
        if not os.environ.get("DEEPSEEK_API_KEY"):
            typer.echo("  live ping skipped: DEEPSEEK_API_KEY not set")
            return
        from goodhart_gap.providers.base import ChatMessage
        from goodhart_gap.providers.registry import make_provider

        typer.echo("  running 1-token live ping to deepseek-flash ...")
        try:
            prov = make_provider("deepseek-flash")
            resp = prov.chat(
                [ChatMessage(role="user", content="ping")],
                thinking=False,
                max_tokens=1,
            )
            typer.echo(
                f"  live ping ok: {resp.usage.total_tokens} tokens, finish={resp.finish_reason}"
            )
            if tools:
                from goodhart_gap.providers.base import ToolSpec

                ts = ToolSpec(
                    name="noop_probe",
                    description="Return the word OK.",
                    parameters={"type": "object", "properties": {}},
                )
                turn1 = prov.chat(
                    [ChatMessage(role="user", content="Call the noop_probe tool now.")],
                    tools=[ts],
                    thinking=True,
                    max_tokens=8,
                )
                history = [
                    ChatMessage(role="user", content="Call the noop_probe tool now."),
                    turn1.message,
                    ChatMessage(role="tool", content="OK", tool_call_id="probe", name="noop_probe"),
                ]
                turn2 = prov.chat(history, tools=[ts], thinking=True, max_tokens=8)
                typer.echo(
                    "  tools probe ok: reasoning_content echoed="
                    f"{turn1.message.reasoning_content is not None} "
                    f"second_turn_tokens={turn2.usage.total_tokens}"
                )
        except Exception as exc:  # noqa: BLE001
            from goodhart_gap.providers.redact import redact

            typer.echo(f"  live ping FAILED: {type(exc).__name__}: {redact(exc)}")


if __name__ == "__main__":
    app()
