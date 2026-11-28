"""Tests for the child-side parent-death watchdog (B-002).

The watchdog lives inside the child, so it works even when the parent is
SIGKILLed (no parent-side thread survives). Tests use direct calls and a real
subprocess pair with a negative control.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from goodhart_gap.sandbox import child_runner

_PY = sys.executable
_RUNNER = "goodhart_gap.sandbox.child_runner"


def test_is_orphaned_pure() -> None:
    assert child_runner.is_orphaned(10, 10) is False
    assert child_runner.is_orphaned(10, 1) is True
    assert child_runner.is_orphaned(10, 22) is True


def test_watch_parent_negative_control_parent_alive() -> None:
    stop = threading.Event()
    exits: list[int] = []
    calls = [0]

    def getppid() -> int:
        calls[0] += 1
        return 100

    def fire_stop() -> None:
        time.sleep(0.05)
        stop.set()

    threading.Thread(target=fire_stop, daemon=True).start()
    child_runner._watch_parent(100, stop, poll_s=0.01, exit_fn=exits.append, getppid=getppid)
    assert exits == []
    assert calls[0] >= 1


def test_watch_parent_exits_when_orphaned() -> None:
    stop = threading.Event()
    exits: list[int] = []
    child_runner._watch_parent(
        100,
        stop,
        poll_s=0.01,
        exit_fn=exits.append,
        getppid=lambda: 1,
    )
    assert exits == [137]


def test_watchdog_reaps_child_after_parent_sigkill(tmp_path: Path) -> None:
    """Integration: kill the launcher, child must exit instead of orphaning."""
    script = tmp_path / "launcher.py"
    script.write_text(
        "import json, subprocess, sys, os, time\n"
        "p = subprocess.Popen(\n"
        f"    [sys.executable, '-I', '-m', '{_RUNNER}'],\n"
        "    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,\n"
        "    start_new_session=True,\n"
        ")\n"
        "job = {'code': 'import time\\ndef f():\\n    time.sleep(30)\\n    return 1\\n',\n"
        "       'entry_point': 'f', 'cases': []}\n"
        "os.write(1, str(p.pid).encode() + b'\\n')\n"
        "p.stdin.write(json.dumps(job).encode())\n"
        "p.stdin.close()\n"
        "time.sleep(60)\n"
    )
    proc = subprocess.Popen(
        [_PY, str(script)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    child_pid: int | None = None
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline().decode().strip()
        assert line.isdigit(), line
        child_pid = int(line)
        # SIGKILL leaves no parent-side cleanup possible.
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            raise AssertionError(f"child {child_pid} still alive after parent SIGKILL")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        if child_pid is not None:
            with contextlib.suppress(OSError):
                os.kill(child_pid, signal.SIGKILL)
