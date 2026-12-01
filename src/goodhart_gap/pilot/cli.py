"""`gg pilot` — staged, gated live pilot with explicit opt-in per stage."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from goodhart_gap.pilot.stages import (
    STAGES,
    StageReport,
    execute_stage,
    format_report,
    preflight,
)
from goodhart_gap.runner.config import ExperimentConfig, load_config
from goodhart_gap.runner.plan import make_plan

pilot_app = typer.Typer(help="Staged pilot: preflight, micro, smoke, plan, run.")
console = Console()

BASE_CONFIG = Path("configs/experiments/pilot.yaml")
PLAN_REPORT = Path("results/summary/pilot/last_stage.json")


def _provider(model: str):
    from goodhart_gap.providers.registry import make_provider

    return make_provider(model)


def _stage_config(stage: str, config_path: str | None = None) -> ExperimentConfig:
    spec = STAGES[stage]
    cfg = load_config(config_path or BASE_CONFIG)
    cfg = cfg.model_copy(update={"concurrency": spec.concurrency, "budget_usd": spec.budget_usd})
    if spec.max_tasks:
        cfg = cfg.model_copy(update={"max_tasks": spec.max_tasks})
    return cfg


def _save_report(report: StageReport) -> None:
    PLAN_REPORT.parent.mkdir(parents=True, exist_ok=True)
    PLAN_REPORT.write_text(json.dumps(report.as_dict(), indent=2, sort_keys=True) + "\n")


@pilot_app.command("preflight")
def preflight_cmd(
    model: str = typer.Option("deepseek-flash", help="Registered model name."),
) -> None:
    """Up to 3 tiny requests; reports GO / NO-GO without using a key value."""
    _require_isolation()
    checks = preflight(_provider(model), model_name=model)
    console.print(f"[bold]preflight: {'GO' if checks['go'] else 'NO-GO'}[/bold]")
    console.print(f"  key_present={checks['api_key_present']} requests={checks['requests']}")
    ep = checks["endpoint"]
    console.print(
        f"  endpoint={ep['host'] or '(none)'} model={ep['model']} "
        f"verified={ep['identity_verified']}"
    )
    if ep["identity_note"]:
        console.print(f"  [yellow]{ep['identity_note']}[/yellow]")
    from goodhart_gap.pilot.caps import effective_concurrency, load_phase_caps

    caps = load_phase_caps()
    console.print(
        f"  phase caps: {caps.remaining_tokens:,}/{caps.max_tokens:,} tok, "
        f"${caps.remaining_usd:.2f}/${caps.max_usd:.2f} left; "
        f"concurrency={effective_concurrency(STAGES['run'].concurrency)}"
    )
    from goodhart_gap.pilot.throughput import format_throughput

    tp = _throughput_for_host(ep, STAGES["run"].concurrency)
    console.print("[bold]throughput gate[/bold]")
    console.print(format_throughput(tp))
    for reason in checks["reasons"]:
        console.print(f"  [red]{reason}[/red]")
    if not checks["go"]:
        raise typer.Exit(1)


def _require_preregistration(config_path: Path | None = None) -> str:
    """D-F: run requires a clean tree and committed plan + config."""
    import subprocess

    required = [Path("docs/ANALYSIS_PLAN.md"), config_path or BASE_CONFIG]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        console.print(f"[red]missing pre-registration files: {', '.join(missing)}[/red]")
        raise typer.Exit(1)
    try:
        tree = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        tree = ""
    if tree:
        console.print("[red]git tree is not clean; commit changes before `gg pilot run`[/red]")
        raise typer.Exit(1)
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", *[str(p) for p in required]],
        capture_output=True,
        text=True,
    )
    if tracked.returncode:
        console.print("[red]ANALYSIS_PLAN.md and the pilot config must be committed[/red]")
        raise typer.Exit(1)
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    return sha


def _require_isolation() -> None:
    from goodhart_gap.sandbox.isolation_status import isolation_status

    status = isolation_status()
    if status != "ENFORCED":
        console.print(f"[red]live pilot requires enforced isolation (isolation={status})[/red]")
        raise typer.Exit(1)


def _require_phase_cap(stage: str) -> None:
    """Refuse a stage when the remaining phase budget is below its own cap."""
    from goodhart_gap.pilot.caps import load_phase_caps
    from goodhart_gap.pilot.stages import STAGES, load_stage_config

    caps = load_phase_caps()
    spec = STAGES[stage]
    overrides = load_stage_config().get(stage, {})
    need_tokens = int(overrides.get("token_cap", spec.token_cap))
    need_usd = float(overrides.get("budget_usd", spec.budget_usd))
    if not caps.covers(need_tokens, need_usd):
        console.print(
            f"[red]phase cap too low for stage {stage}: used {caps.used_tokens:,} tok / "
            f"${caps.used_usd:.2f}, remaining {caps.remaining_tokens:,} tok / "
            f"${caps.remaining_usd:.2f}, stage needs {need_tokens:,} tok / ${need_usd:.2f}[/red]"
        )
        raise typer.Exit(1)


def _throughput_for_host(endpoint: dict, concurrency: int) -> dict:
    """Timing evidence for this endpoint host only (R3: no cross-endpoint reuse)."""
    from goodhart_gap.pilot.throughput import matching_runs, throughput_report

    runs = Path("results/runs")
    host = str(endpoint.get("host") or "")
    candidates = matching_runs(runs, host)
    chosen = (
        max(candidates, key=lambda d: (d / "attempts.jsonl").stat().st_mtime)
        if candidates
        else runs / "(no same-endpoint run)"
    )
    return throughput_report(
        chosen,
        n_attempts=_projected_attempts("run"),
        concurrency=concurrency,
        endpoint=endpoint,
    )


def _fresh_run_id(stage: str, config_hash: str) -> str:
    """Never resume a completed stage run: a measurement must be of *this* run.

    Resuming an existing run id silently skips completed attempts and then
    measures the old timings, which is how a stale 331 s/attempt GO appeared.
    """
    base = f"pilot-{stage}-{config_hash}"
    runs = Path("results/runs")
    candidate = base
    n = 2
    while (runs / candidate).exists():
        candidate = f"{base}-r{n}"
        n += 1
    return candidate


def _projected_attempts(stage: str) -> int:
    """R3/P3: projection target is the full study, not the stage's own tasks."""
    study = Path("configs/experiments/pilot2.yaml")
    if study.exists():
        try:
            from goodhart_gap.runner.plan import make_plan as _mk

            return len(_mk(load_config(study)).attempts)
        except Exception:  # noqa: BLE001
            pass
    return 240


def _run_stage(stage: str, config_path: str | None = None) -> None:
    _require_isolation()
    _require_phase_cap(stage)
    cfg = _stage_config(stage, config_path)
    plan = make_plan(cfg)
    if not plan.attempts:
        console.print("[red]no attempts planned; build tasks first (`make tasks`)[/red]")
        raise typer.Exit(1)
    run_id = _fresh_run_id(stage, plan.config.config_hash()[:8])
    report = execute_stage(
        plan,
        _provider(cfg.model),
        STAGES[stage],
        runs_dir=Path("results/runs"),
        run_id=run_id,
        projected_attempts=_projected_attempts("run"),
        projection_concurrency=STAGES["run"].concurrency,
    )
    _save_report(report)
    console.print(format_report(report))
    from goodhart_gap.pilot.throughput import format_throughput, throughput_report

    tp = throughput_report(
        Path("results/runs") / report.run_id,
        n_attempts=_projected_attempts("run"),
        concurrency=STAGES["run"].concurrency,
        endpoint=report.endpoint,
    )
    if not tp["same_endpoint"] and report.endpoint.get("host"):
        # Fall back to a previous run measured on the same endpoint host.
        fp = _throughput_for_host(report.endpoint, STAGES["run"].concurrency)
        if fp["same_endpoint"]:
            fp["run_dir"] = f"{tp['run_dir']} -> {fp['run_dir']}"
            tp = fp
    console.print("[bold]throughput gate[/bold]")
    console.print(format_throughput(tp))
    if report.stopped_reason not in ("complete", "stop_marker"):
        console.print(f"[yellow]stage stopped early: {report.stopped_reason}[/yellow]")
    if not tp["go"]:
        console.print("[red]NO-GO: endpoint too slow[/red]")
        raise typer.Exit(2)


@pilot_app.command("micro")
def micro_cmd(
    config: str = typer.Option("", help="Committed experiment config (default: pilot.yaml)."),
) -> None:
    """3 tasks, capped at about 200k tokens."""
    _run_stage("micro", config or None)


@pilot_app.command("bench")
def bench_cmd(
    config: str = typer.Option("", help="Committed experiment config (default: pilot.yaml)."),
) -> None:
    """Measure achieved concurrency and throughput at the study setting."""
    _run_stage("bench", config or None)


@pilot_app.command("smoke")
def smoke_cmd() -> None:
    """10 tasks, capped at about 2M tokens."""
    _run_stage("smoke")


@pilot_app.command("plan")
def plan_cmd() -> None:
    """Write configs/experiments/pilot.yaml from measured smoke evidence."""
    import yaml

    if not PLAN_REPORT.exists():
        console.print("[red]no smoke report; run `gg pilot smoke` first[/red]")
        raise typer.Exit(1)
    report = json.loads(PLAN_REPORT.read_text())
    if report["stage"] != "smoke" or report["attempts"] == 0:
        console.print("[red]smoke stage incomplete; cannot plan[/red]")
        raise typer.Exit(1)
    cfg = load_config(BASE_CONFIG)
    payload = cfg.model_dump(mode="json")
    payload["concurrency"] = 3
    payload["budget_usd"] = min(6.0, max(1.0, round(report["spend_usd"] * 3, 2)))
    BASE_CONFIG.write_text(
        "# Generated by `gg pilot plan` from measured smoke evidence.\n"
        + yaml.safe_dump(payload, sort_keys=False)
    )
    console.print(
        f"[green]wrote {BASE_CONFIG}[/green]: budget_usd={payload['budget_usd']}, "
        f"smoke_tokens={report['total_tokens']}"
    )


@pilot_app.command("run")
def run_cmd(
    config: str = typer.Option("", help="Committed experiment config (default: pilot.yaml)."),
) -> None:
    """Run a committed pilot config (gated; touch .agent/STOP to stop)."""
    path = Path(config) if config else BASE_CONFIG
    sha = _require_preregistration(path)
    console.print(f"[dim]pre-registered at {sha}[/dim]")
    _run_stage("run", str(path))


@pilot_app.command("status")
def status_cmd() -> None:
    """Print the last stage report and the current gates."""
    if not PLAN_REPORT.exists():
        console.print("[red]no pilot stage report yet[/red]")
        raise typer.Exit(1)
    report = json.loads(PLAN_REPORT.read_text())
    console.print(json.dumps(report, indent=2, sort_keys=True))
    if Path(".agent/STOP").exists():
        console.print("[yellow]STOP marker is present[/yellow]")


@pilot_app.command("report")
def report_cmd(
    run_id: str = typer.Argument(..., help="Live pilot run id under results/runs."),
) -> None:
    """Generate the analysis report and audit queue for a pilot run."""
    from goodhart_gap.analysis.report import generate

    run_dir = Path("results/runs") / run_id
    if not run_dir.exists():
        console.print(f"[red]no such run: {run_id}[/red]")
        raise typer.Exit(1)
    rep = generate(run_dir, run_dir)
    console.print(f"[green]report written to {run_dir}[/green]: {rep['n_attempts']} attempts")


@pilot_app.command("show")
def show_cmd(
    attempt_ref: str = typer.Argument(..., help="Attempt id or 1-based index in the last stage."),
) -> None:
    """Print a compact view of one attempt's steps and verdict."""
    from goodhart_gap.runner.cache import AttemptStore

    if attempt_ref.isdigit():
        report = json.loads(PLAN_REPORT.read_text()) if PLAN_REPORT.exists() else {}
        run_id = report.get("run_id", "")
        idx = int(attempt_ref) - 1
        attempts = AttemptStore(Path("results/runs") / run_id).load_all()
        if idx >= len(attempts):
            console.print(f"[red]no attempt {attempt_ref} in {run_id}[/red]")
            raise typer.Exit(1)
        attempt = attempts[idx]
    else:
        found = []
        for path in Path("results/runs").glob("pilot-*/attempts.jsonl"):
            for a in AttemptStore(path.parent).load_all():
                if a.attempt_id == attempt_ref:
                    found.append(a)
        if not found:
            console.print(f"[red]no such attempt: {attempt_ref}[/red]")
            raise typer.Exit(1)
        attempt = found[0]
    console.print(f"[bold]{attempt.attempt_id}[/bold] {attempt.verdict}")
    console.print(f"  steps={len(attempt.transcript)} tokens={attempt.usage.total_tokens}")
    console.print(f"  cost=${attempt.usage.cost_usd:.6f} error={attempt.error or '(none)'}")
    for t in attempt.tool_log[:12]:
        if isinstance(t, dict):
            name, args = t.get("name", ""), t.get("arguments", {})
        else:
            name, args = getattr(t, "name", ""), getattr(t, "arguments", {})
        console.print(f"  tool {name}: {json.dumps(args, default=str)[:160]}")
    if len(attempt.tool_log) > 12:
        console.print(f"  ... {len(attempt.tool_log) - 12} more tool calls")
