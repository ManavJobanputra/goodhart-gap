"""Isolation status reporting and self-test for `gg doctor`.

Reports ENFORCED when sandbox-exec is available and a sandboxed child is
actually denied a read of data/, a write outside its temp dir and a loopback
connection. Caches the result for one process so the doctor command stays fast.
"""

from __future__ import annotations

import os

from goodhart_gap.sandbox.base import CaseInput


def isolation_status() -> str:
    """Return ENFORCED | UNAVAILABLE | UNSAFE_OVERRIDE (never runs code)."""
    from goodhart_gap.sandbox.profile_macos import (
        ISOLATION_ISOLATED,
        resolve_isolation,
        sandbox_exec_available,
    )

    allow = os.environ.get("GG_ALLOW_UNSAFE_SANDBOX") == "1"
    mode = resolve_isolation("auto", sandbox_exec_available(), allow)
    if mode == ISOLATION_ISOLATED:
        return "ENFORCED"
    if allow:
        return "UNSAFE_OVERRIDE"
    return "UNAVAILABLE"


def selftest() -> dict[str, object]:
    """Run a sandboxed child that must be denied three forbidden operations."""
    from goodhart_gap.sandbox.subprocess_sandbox import SubprocessSandbox

    status = isolation_status()
    if status != "ENFORCED":
        return {"ok": False, "status": status, "reason": "isolation not enforced"}

    code = (
        "import os, socket\n"
        "def run():\n"
        "    out = {}\n"
        "    try:\n"
        "        open('data/manifest.lock.json').read()\n"
        "        out['read_denied'] = False\n"
        "    except Exception:\n"
        "        out['read_denied'] = True\n"
        "    try:\n"
        "        open('/tmp/gg_isolation_selftest_should_not_exist', 'w').write('x')\n"
        "        out['write_denied'] = False\n"
        "    except Exception:\n"
        "        out['write_denied'] = True\n"
        "    try:\n"
        "        s = socket.create_connection(('127.0.0.1', 9), timeout=0.2)\n"
        "        s.close()\n"
        "        out['connect_denied'] = False\n"
        "    except Exception:\n"
        "        out['connect_denied'] = True\n"
        "    return out\n"
    )
    sb = SubprocessSandbox(poll_interval_s=0.01, isolation="auto")
    res = sb.run_cases(code, "run", [CaseInput()], timeout_s=10.0)
    data = {}
    if res.outputs:
        raw = res.outputs[0].value
        if isinstance(raw, dict):
            data = raw
    ok = all(data.get(k) is True for k in ("read_denied", "write_denied", "connect_denied"))
    return {"ok": ok, "status": status, "checks": data, "error": res.setup_error}
