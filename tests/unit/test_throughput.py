"""Tests for the R3/P3 endpoint throughput gate."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from goodhart_gap.pilot.throughput import (
    measure_seconds_per_attempt,
    project_hours,
    throughput_report,
)

HOST = "api.deepseek.com"


def _write_run(tmp: Path, durations: list[float], host: str = HOST) -> Path:
    run = tmp / "run"
    run.mkdir()
    base = datetime(2026, 11, 30, 12, 0, 0)
    lines = []
    for i, secs in enumerate(durations):
        start = base + timedelta(seconds=i * 1000)
        end = start + timedelta(seconds=secs)
        lines.append(
            json.dumps(
                {
                    "attempt_id": f"a{i}",
                    "started_at": start.isoformat(),
                    "finished_at": end.isoformat(),
                    "endpoint": {"host": host},
                }
            )
        )
    (run / "attempts.jsonl").write_text("\n".join(lines) + "\n")
    return run


ENDPOINT = {"host": HOST, "model": "deepseek-flash", "identity_verified": True}


def test_measure_seconds_per_attempt(tmp_path: Path) -> None:
    run = _write_run(tmp_path, [60.0, 120.0, 180.0])
    assert measure_seconds_per_attempt(run) == 120.0


def test_measure_missing_file(tmp_path: Path) -> None:
    assert measure_seconds_per_attempt(tmp_path / "nope") is None


def test_measure_ignores_untimed(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    (run / "attempts.jsonl").write_text(json.dumps({"attempt_id": "x"}) + "\n")
    assert measure_seconds_per_attempt(run) is None


def test_project_hours_scales_with_concurrency() -> None:
    assert project_hours(240, 750.0, 3) == 240 * 750.0 / 3 / 3600.0
    assert project_hours(240, 750.0, 1) == 240 * 750.0 / 3600.0


def test_gate_no_go_when_too_slow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GG_MAX_PROJECTED_HOURS", "10")
    run = _write_run(tmp_path, [750.0] * 4)  # 16.7h at concurrency 3 for 240
    report = throughput_report(run, n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["go"] is False
    assert report["projected_hours"] > 10
    assert report["seconds_per_attempt"] == 750.0


def test_gate_go_when_fast(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GG_MAX_PROJECTED_HOURS", "10")
    run = _write_run(tmp_path, [100.0] * 4)  # 2.2h for 240 at concurrency 3
    report = throughput_report(run, n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["go"] is True
    assert report["projected_hours"] < 10


def test_gate_unknown_without_timings(tmp_path: Path) -> None:
    report = throughput_report(tmp_path / "nope", n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["go"] is False
    assert report["projected_hours"] is None
    assert report["seconds_per_attempt"] is None


def test_cross_endpoint_timings_ignored(tmp_path: Path, monkeypatch) -> None:
    # A slow proxy run must not condemn an unmeasured official endpoint.
    monkeypatch.setenv("GG_MAX_PROJECTED_HOURS", "10")
    run = _write_run(tmp_path, [750.0] * 4, host="100milionseek.top")
    report = throughput_report(run, n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["same_endpoint"] is False
    assert report["seconds_per_attempt"] is None
    assert report["go"] is False
