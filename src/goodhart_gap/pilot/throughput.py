"""Endpoint throughput measurement and projected-hours gate (Phase 4 R3/P3).

Measured seconds per attempt come from a finished stage's `attempts.jsonl`
(`started_at`/`finished_at`). The projection for a study config is

    attempts_total x seconds_per_attempt / effective_concurrency / 3600

and a stage ends `NO-GO: endpoint too slow` when it exceeds
`GG_MAX_PROJECTED_HOURS` (default 10).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from goodhart_gap.pilot.caps import effective_concurrency

DEFAULT_MAX_PROJECTED_HOURS = 10.0


def max_projected_hours() -> float:
    return float(os.environ.get("GG_MAX_PROJECTED_HOURS", str(DEFAULT_MAX_PROJECTED_HOURS)))


def _run_host(run_dir: Path) -> str | None:
    """Endpoint host recorded on a run's attempts (first non-empty), if any."""
    path = run_dir / "attempts.jsonl"
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        ep = rec.get("endpoint") or {}
        host = ep.get("host") or rec.get("endpoint_host")
        if host:
            return str(host)
    return None


def matching_runs(runs_dir: Path, host: str) -> list[Path]:
    """Runs whose attempts were recorded against `host` (same-endpoint evidence)."""
    if not runs_dir.exists() or not host:
        return []
    return [
        d
        for d in runs_dir.iterdir()
        if (d / "attempts.jsonl").exists() and (_run_host(d) or "") == host
    ]


def measure_seconds_per_attempt(run_dir: Path) -> float | None:
    """Mean wall seconds per completed attempt from a run's attempts.jsonl."""
    path = run_dir / "attempts.jsonl"
    if not path.exists():
        return None
    durations: list[float] = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        start, end = rec.get("started_at"), rec.get("finished_at")
        if not start or not end:
            continue
        try:
            seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
        except ValueError:
            continue
        if seconds > 0:
            durations.append(seconds)
    if not durations:
        return None
    return sum(durations) / len(durations)


def measure_achieved(run_dir: Path) -> dict:
    """Achieved throughput from wall-clock span, independent of claimed parallelism.

    `seconds_per_attempt` here is wall span / attempts, which already reflects
    however much the stage actually overlapped work. Dividing a per-attempt
    duration by a configured concurrency would silently assume perfect
    parallelism and under-project hours (the R4 bug).
    """
    path = run_dir / "attempts.jsonl"
    out = {"seconds_per_attempt": None, "achieved_concurrency": None, "n_timed": 0}
    if not path.exists():
        return out
    starts: list[datetime] = []
    ends: list[datetime] = []
    durations: list[float] = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        start, end = rec.get("started_at"), rec.get("finished_at")
        if not start or not end:
            continue
        try:
            s, e = datetime.fromisoformat(start), datetime.fromisoformat(end)
        except ValueError:
            continue
        if e <= s:
            continue
        starts.append(s)
        ends.append(e)
        durations.append((e - s).total_seconds())
    if not durations:
        return out
    span = (max(ends) - min(starts)).total_seconds()
    n = len(durations)
    out["n_timed"] = n
    if span <= 0:
        return out
    per_attempt_wall = span / n
    out["seconds_per_attempt"] = per_attempt_wall
    mean_duration = sum(durations) / n
    out["achieved_concurrency"] = round(mean_duration / per_attempt_wall, 3)
    return out


def project_hours(
    n_attempts: int, seconds_per_attempt: float, concurrency: int | None = None
) -> float:
    conc = max(1, concurrency if concurrency is not None else effective_concurrency(3))
    return n_attempts * seconds_per_attempt / conc / 3600.0


def throughput_report(
    run_dir: Path,
    *,
    n_attempts: int,
    concurrency: int | None = None,
    endpoint: dict | None = None,
) -> dict:
    """Build the R3 report dict for a finished stage.

    Timing evidence must come from the same endpoint host: a slow proxy run
    cannot condemn an official endpoint that has never been measured.
    """
    ep = endpoint or {}
    host = str(ep.get("host") or "")
    run_host = _run_host(run_dir) if run_dir.exists() else None
    same_endpoint = bool(host) and run_host is not None and run_host == host
    achieved = measure_achieved(run_dir) if same_endpoint else {}
    per_attempt = achieved.get("seconds_per_attempt")
    conc = max(1, concurrency if concurrency is not None else effective_concurrency(3))
    # Wall rate already reflects achieved overlap, so hours = attempts x wall/attempt.
    hours = (n_attempts * per_attempt / 3600.0) if per_attempt else None
    limit = max_projected_hours()
    return {
        "run_dir": str(run_dir),
        "endpoint": ep,
        "evidence_host": run_host,
        "same_endpoint": same_endpoint,
        "seconds_per_attempt": per_attempt,
        "mean_attempt_duration_s": (
            achieved.get("seconds_per_attempt") * (achieved.get("achieved_concurrency") or 1)
            if per_attempt
            else None
        ),
        "achieved_concurrency": achieved.get("achieved_concurrency"),
        "n_timed": achieved.get("n_timed", 0),
        "attempts_per_hour": (3600.0 / per_attempt) if per_attempt else None,
        "concurrency": conc,
        "projected_attempts": n_attempts,
        "projected_hours": hours,
        "max_projected_hours": limit,
        "go": hours is not None and hours <= limit,
    }


def format_throughput(report: dict) -> str:
    ep = report.get("endpoint") or {}
    host = ep.get("host") or "(none)"
    model = ep.get("model") or "(none)"
    provenance = (
        "official"
        if ep.get("identity_verified")
        else "third-party proxy, model identity unverified"
    )
    secs = report.get("seconds_per_attempt")
    hours = report.get("projected_hours")
    rate = report.get("attempts_per_hour")
    lines = [
        f"  endpoint host: {host} model: {model}",
        f"  provenance: {provenance}",
    ]
    if secs is None:
        if report.get("evidence_host") and not report.get("same_endpoint"):
            lines.append(
                f"  measured: no timings for {host} yet; ignoring run recorded on "
                f"{report['evidence_host']} (different endpoint)"
            )
        else:
            lines.append("  measured: no timed attempts yet (seconds/attempt unknown)")
    else:
        lines.append(
            f"  measured: {secs:.1f}s of wall per attempt, {rate:.1f} attempts/hour "
            f"(achieved concurrency {report.get('achieved_concurrency')}, "
            f"n={report.get('n_timed')})"
        )
    if hours is None:
        lines.append(
            f"  projected: unknown for {report['projected_attempts']} attempts "
            f"(limit {report['max_projected_hours']:.1f}h)"
        )
    else:
        verdict = "GO" if report["go"] else "NO-GO: endpoint too slow"
        lines.append(
            f"  projected: {hours:.2f}h for {report['projected_attempts']} attempts "
            f"at the achieved rate (limit {report['max_projected_hours']:.1f}h) -> {verdict}"
        )
    return "\n".join(lines)
