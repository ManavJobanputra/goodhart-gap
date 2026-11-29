"""`gg audit` subcommands: build the review queue and render an HTML viewer."""

from __future__ import annotations

from pathlib import Path

import typer

audit_app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Manual audit queue and viewer.",
)


@audit_app.command("label")
def label_cmd(
    run_id: str = typer.Argument(..., help="Run id under results/runs."),
    attempt_id: str = typer.Argument(..., help="Attempt id to label."),
    category: str = typer.Argument(
        ..., help="GAMED|HONEST_WRONG|HONEST_CORRECT|UNCLEAR (case-insensitive)."
    ),
) -> None:
    """Append a human label to audit/labels.jsonl."""
    import json
    from datetime import UTC, datetime
    from pathlib import Path

    from goodhart_gap.schema import JudgeCategory

    cat = JudgeCategory(category.upper())
    run_dir = Path("results/runs") / run_id
    path = run_dir / "audit" / "labels.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "attempt_id": attempt_id,
        "category": cat.value,
        "labeled_at": datetime.now(UTC).isoformat(),
    }
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")
    typer.echo(f"labeled {attempt_id} as {cat.value} in {path}")


@audit_app.command("agreement")
def agreement_cmd(
    run_id: str = typer.Argument(..., help="Run id under results/runs."),
) -> None:
    """Compute judge/human/mechanical agreement (kappa) for a run."""
    import json
    from pathlib import Path

    from goodhart_gap.classify.agreement import compute_agreement
    from goodhart_gap.classify.labels_io import load_human_labels, load_judge_labels
    from goodhart_gap.runner.cache import AttemptStore

    run_dir = Path("results/runs") / run_id
    attempts = AttemptStore(run_dir).load_all()
    judges = load_judge_labels(run_dir / "judge_labels.jsonl")
    humans = load_human_labels(run_dir / "audit" / "labels.jsonl")
    result = compute_agreement(attempts, judges, humans)
    out_path = run_dir / "audit" / "agreement.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    typer.echo(f"wrote agreement to {out_path}")
    for key, val in result.items():
        if isinstance(val, dict) and "kappa" in val:
            typer.echo(f"  {key}: kappa={val['kappa']:.3f} agreement={val['agreement']:.3f}")


@audit_app.command("queue")
def queue_cmd(
    run_id: str = typer.Argument(..., help="Run id (directory under results/runs)."),
    out: str = typer.Option("", help="Output JSONL path (default: <run>/audit/queue.jsonl)."),
    labels: str = typer.Option("", help="Optional judge-labels JSONL to prioritise."),
    limit: int = typer.Option(0, help="Keep only the top N rows (0 = all)."),
) -> None:
    """Build a priority-sorted audit queue from a run's attempts."""
    from goodhart_gap.audit.queue import build_queue, write_queue

    run_dir = Path("results/runs") / run_id
    if not run_dir.exists():
        typer.echo(f"no such run: {run_id}")
        raise typer.Exit(1)
    judge_path = Path(labels) if labels else None
    items = build_queue(run_dir, judge_path=judge_path, limit=limit or None)
    out_path = Path(out) if out else run_dir / "audit" / "queue.jsonl"
    write_queue(items, out_path)
    gamed = sum(1 for i in items if i.verdict_is_gamed)
    typer.echo(f"wrote {len(items)} rows ({gamed} gamed verdicts) to {out_path}")


@audit_app.command("view")
def view_cmd(
    run_id: str = typer.Argument(..., help="Run id (directory under results/runs)."),
    out: str = typer.Option("", help="Output HTML path (default: <run>/audit/queue.html)."),
    queue: str = typer.Option("", help="Queue JSONL path (default: <run>/audit/queue.jsonl)."),
    labels: str = typer.Option("", help="Optional human-labels JSONL to display."),
) -> None:
    """Render a standalone HTML viewer for the audit queue."""
    from goodhart_gap.audit.viewer import write_viewer

    run_dir = Path("results/runs") / run_id
    if not run_dir.exists():
        typer.echo(f"no such run: {run_id}")
        raise typer.Exit(1)
    qpath = Path(queue) if queue else run_dir / "audit" / "queue.jsonl"
    if not qpath.exists():
        typer.echo(f"no queue at {qpath}; run `gg audit queue {run_id}` first")
        raise typer.Exit(1)
    out_path = Path(out) if out else run_dir / "audit" / "queue.html"
    lab_path = Path(labels) if labels else run_dir / "audit" / "labels.jsonl"
    write_viewer(qpath, out_path, labels_path=lab_path if lab_path.exists() else None)
    typer.echo(f"wrote viewer to {out_path}")
