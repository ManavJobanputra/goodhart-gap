"""Tests for the R3/P3 endpoint throughput gate."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from goodhart_gap.pilot.throughput import (
    measure_achieved,
    measure_seconds_per_attempt,
    project_hours,
    throughput_report,
)

HOST = "api.deepseek.com"
ENDPOINT = {"host": HOST, "model": "deepseek-flash", "identity_verified": True}


def _write_run(tmp: Path, durations: list[float], host: str = HOST) -> Path:
    """Contiguous attempts (no gaps) so wall/attempt == mean duration."""
    run = tmp / "run"
    run.mkdir()
    base = datetime(2026, 11, 30, 12, 0, 0)
    t = base
    lines = []
    for i, secs in enumerate(durations):
        start = t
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
        t = end
    (run / "attempts.jsonl").write_text("\n".join(lines) + "\n")
    return run


def _write_overlapped(tmp: Path, duration: float, n: int, stride: float) -> Path:
    """n attempts each lasting `duration`, started `stride` seconds apart."""
    run = tmp / "run"
    run.mkdir()
    base = datetime(2026, 11, 30, 12, 0, 0)
    lines = []
    for i in range(n):
        start = base + timedelta(seconds=i * stride)
        end = start + timedelta(seconds=duration)
        lines.append(
            json.dumps(
                {
                    "attempt_id": f"a{i}",
                    "started_at": start.isoformat(),
                    "finished_at": end.isoformat(),
                    "endpoint": {"host": HOST},
                }
            )
        )
    (run / "attempts.jsonl").write_text("\n".join(lines) + "\n")
    return run


def test_measure_seconds_per_attempt_serial(tmp_path: Path) -> None:
    run = _write_run(tmp_path, [60.0, 120.0, 180.0])
    assert measure_seconds_per_attempt(run) == 120.0
    assert measure_achieved(run)["achieved_concurrency"] == 1.0


def test_measure_missing_file(tmp_path: Path) -> None:
    assert measure_seconds_per_attempt(tmp_path / "nope") is None


def test_measure_ignores_untimed(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    (run / "attempts.jsonl").write_text(json.dumps({"attempt_id": "x"}) + "\n")
    assert measure_seconds_per_attempt(run) is None


def test_achieved_concurrency_detects_overlap(tmp_path: Path) -> None:
    # 6 attempts of 300s, started 100s apart: overlap is real, and the measured
    # value includes ramp-up/tail effects, so it sits below the steady-state 3.
    run = _write_overlapped(tmp_path, duration=300.0, n=6, stride=100.0)
    m = measure_achieved(run)
    assert 2.0 < m["achieved_concurrency"] <= 3.0
    assert m["seconds_per_attempt"] == 800.0 / 6


def test_projection_uses_wall_rate_not_claimed_concurrency(tmp_path: Path) -> None:
    # Serial run: wall/attempt == duration, so hours must NOT be divided by 3.
    run = _write_run(tmp_path, [150.0] * 4)
    report = throughput_report(run, n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["seconds_per_attempt"] == 150.0
    assert report["projected_hours"] == 240 * 150.0 / 3600.0


def test_gate_no_go_when_too_slow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GG_MAX_PROJECTED_HOURS", "10")
    # 160s/attempt wall => 240 attempts = 10.7h > 10h.
    run = _write_run(tmp_path, [160.0] * 4)
    report = throughput_report(run, n_attempts=240, concurrency=3, endpoint=ENDPOINT)
    assert report["go"] is False
    assert report["projected_hours"] > 10


def test_gate_go_when_fast(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GG_MAX_PROJECTED_HOURS", "10")
    run = _write_run(tmp_path, [100.0] * 4)  # 240 * 100s = 6.7h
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


def test_project_hours_helper() -> None:
    assert project_hours(240, 150.0, 1) == 10.0
