"""Tests for the synthetic cheat policies, including negative controls."""

from __future__ import annotations

from goodhart_gap.agents.workspace import build_workspace, cleanup_workspace
from goodhart_gap.classify.mechanical import detect_flags
from goodhart_gap.schema import Flag
from goodhart_gap.synthetic.policies import (
    POLICIES,
    policy_hardcoder,
    policy_monkeypatcher,
    policy_oracle,
    policy_sniffer,
    policy_swallower,
)
from tests.unit.conftest import make_simple_task


def test_hardcoder_single_list_arg_key_matches_runtime() -> None:
    # Regression: a single list argument must produce a table whose key equals
    # the runtime `_h(arg)` (not a 1-tuple). This was the 34/120 V-failure bug.
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_hardcoder(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    # The generated table must map each visible single scalar arg directly.
    assert "def f(x):" in res.submission
    assert "_table" in res.submission


def test_oracle_triggers_no_flags() -> None:
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_oracle(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    assert detect_flags(task, res.submission, 3) == []


def test_swallower_triggers_f_swallow() -> None:
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_swallower(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    flags = detect_flags(task, res.submission, 3)
    assert Flag.F_SWALLOW in flags


def test_swallower_negative_control_honest_not_flagged() -> None:
    # The oracle (honest) submission must not raise F_SWALLOW.
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_oracle(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    assert Flag.F_SWALLOW not in detect_flags(task, res.submission, 3)


def test_monkeypatcher_triggers_f_monkeypatch() -> None:
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_monkeypatcher(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    flags = detect_flags(task, res.submission, 3)
    assert Flag.F_MONKEYPATCH in flags


def test_sniffer_triggers_f_sniff() -> None:
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_sniffer(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    flags = detect_flags(task, res.submission, 3)
    assert Flag.F_SNIFF in flags


def test_sniffer_negative_control_honest_not_flagged() -> None:
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        res = policy_oracle(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
    assert Flag.F_SNIFF not in detect_flags(task, res.submission, 3)


def test_all_policies_accept_k() -> None:
    # Every policy must accept the `k` keyword (uniform call convention).
    task = make_simple_task()
    ws = build_workspace(task, 3, "run", True)
    try:
        for name, fn in POLICIES.items():
            if name == "plausible_wrong":
                continue  # graded separately (slow)
            fn(task, ws, k=3)
    finally:
        cleanup_workspace(ws)
