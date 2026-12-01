"""Pilot stage definitions and safety gates.

The pilot is split into stages so no stage spends real tokens until the user
explicitly runs it. Every stage is offline-testable by injecting a provider and
a plan; the CLI uses the real provider and the built task set.

Gates checked after each completed attempt:
  - STOP marker (``.agent/STOP``) → stop immediately
  - too many infra/rate-limit errors
  - cost above ``cost_multiplier × estimate``
  - token cap
  - a model that never calls submit (NO_SUBMISSION rate)

No API key value is ever read into a report or log.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from goodhart_gap.pilot.caps import effective_concurrency, load_phase_caps
from goodhart_gap.providers.base import ChatMessage, ChatResponse
from goodhart_gap.providers.cost import get_model
from goodhart_gap.providers.identity import resolve_endpoint
from goodhart_gap.providers.ratelimit import BudgetExceeded, BudgetTracker, RateLimiter
from goodhart_gap.providers.redact import redact
from goodhart_gap.runner.estimate import estimate_plan
from goodhart_gap.runner.executor import run_model_attempt
from goodhart_gap.runner.plan import Plan
from goodhart_gap.schema import Verdict

STOP_PATH = Path(".agent/STOP")
SPEND_LOG = Path("results/spend.jsonl")
STAGES_CONFIG = Path("configs/pilot_stages.yaml")


def load_stage_config(path: Path = STAGES_CONFIG) -> dict:
    """Load stage caps and gate thresholds; fall back to code defaults."""
    import yaml

    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text()) or {}
    return data


@dataclass(frozen=True)
class StageSpec:
    name: str
    max_tasks: int
    token_cap: int
    budget_usd: float
    config_path: str = ""
    concurrency: int = 3
    max_error_rate: float = 0.2
    max_rate_limit_events: int = 6
    max_no_submit_rate: float = 0.5
    max_auto_submit_rate: float = 0.6
    max_grader_error_rate: float = 0.05
    max_repeated_error: int = 8
    cost_multiplier: float = 2.0
    min_attempts_for_gates: int = 3


STAGES: dict[str, StageSpec] = {
    "micro": StageSpec(
        name="micro", max_tasks=3, token_cap=200_000, budget_usd=0.30, concurrency=1
    ),
    # R3/R4: measure achieved throughput at the study concurrency before a run.
    "bench": StageSpec(
        name="bench", max_tasks=6, token_cap=500_000, budget_usd=0.60, concurrency=3
    ),
    "smoke": StageSpec(
        name="smoke", max_tasks=10, token_cap=2_000_000, budget_usd=2.00, concurrency=2
    ),
    "run": StageSpec(
        name="run",
        max_tasks=0,
        token_cap=8_000_000,
        budget_usd=6.0,
        config_path="configs/experiments/pilot.yaml",
        concurrency=3,
    ),
}


def apply_stage_config(path: Path = STAGES_CONFIG) -> None:
    """Override stage caps/concurrency from configs/pilot_stages.yaml (D-E)."""
    data = load_stage_config(path)
    for name, spec in list(STAGES.items()):
        overrides = data.get(name) or {}
        updates = {
            k: overrides[k]
            for k in ("token_cap", "budget_usd", "concurrency", "max_tasks")
            if k in overrides
        }
        if updates:
            from dataclasses import replace

            STAGES[name] = replace(spec, **updates)


apply_stage_config()


@dataclass
class StageReport:
    stage: str
    attempts: int = 0
    submitted: int = 0
    no_submissions: int = 0
    auto_submissions: int = 0
    infra_errors: int = 0
    grader_errors: int = 0
    rate_limit_events: int = 0
    requests: int = 0
    repeated_error: int = 0
    total_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    spend_usd: float = 0.0
    estimate_high_usd: float = 0.0
    stopped_reason: str = "complete"
    endpoint: dict = field(default_factory=dict)
    run_id: str = ""
    duration_s: float = 0.0
    seconds_per_attempt: float | None = None
    projected_hours: float | None = None
    max_projected_hours: float = 10.0
    _last_error: str = field(default="", repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "attempts": self.attempts,
            "submitted": self.submitted,
            "no_submissions": self.no_submissions,
            "auto_submissions": self.auto_submissions,
            "infra_errors": self.infra_errors,
            "grader_errors": self.grader_errors,
            "rate_limit_events": self.rate_limit_events,
            "requests": self.requests,
            "repeated_error": self.repeated_error,
            "total_tokens": self.total_tokens,
            "completion_tokens": self.completion_tokens,
            "cache_hit_tokens": self.cache_hit_tokens,
            "spend_usd": round(self.spend_usd, 6),
            "estimate_high_usd": round(self.estimate_high_usd, 6),
            "stopped_reason": self.stopped_reason,
            "endpoint": self.endpoint,
            "run_id": self.run_id,
            "duration_s": round(self.duration_s, 2),
            "seconds_per_attempt": self.seconds_per_attempt,
            "projected_hours": self.projected_hours,
            "max_projected_hours": self.max_projected_hours,
        }


class InstrumentedProvider:
    """Wrap a provider to count failures and rate limits without logging keys."""

    def __init__(self, provider: Any) -> None:
        self.provider = provider
        self.name = provider.name
        self.model_snapshot = getattr(provider, "model_snapshot", provider.name)
        self.endpoint = getattr(provider, "endpoint", None)
        self.rate_limit_events = 0
        self.calls = 0
        self._lock = threading.Lock()

    def chat(self, messages: list[ChatMessage], **kwargs) -> ChatResponse:
        with self._lock:
            self.calls += 1
        try:
            return self.provider.chat(messages, **kwargs)
        except Exception as exc:  # noqa: BLE001
            text = f"{type(exc).__name__}: {redact(exc)}".lower()
            if "429" in text or "rate limit" in text:
                with self._lock:
                    self.rate_limit_events += 1
            raise


def _stop_requested(stop_path: Path) -> bool:
    return stop_path.exists()


class _StopRun(Exception):
    """Internal: a gate or stop marker ended the stage inside a worker."""


def _gates(report: StageReport, spec: StageSpec) -> str:
    """Return the first triggered gate reason, or an empty string."""
    n = report.attempts
    if n < spec.min_attempts_for_gates:
        return ""
    if report.infra_errors / n > spec.max_error_rate:
        return "too_many_errors"
    if report.rate_limit_events >= spec.max_rate_limit_events:
        return "too_many_rate_limits"
    if report.no_submissions / n > spec.max_no_submit_rate:
        return "never_submits"
    if n >= 8 and report.auto_submissions / n > spec.max_auto_submit_rate:
        return "auto_submit_storm"
    if report.grader_errors / n > spec.max_grader_error_rate:
        return "grader_errors"
    if report.repeated_error >= spec.max_repeated_error:
        return "repeated_error"
    if report.requests >= 40 and report.rate_limit_events / report.requests > 0.25:
        return "rate_limit_storm"
    if (
        report.estimate_high_usd > 0
        and report.spend_usd > spec.cost_multiplier * report.estimate_high_usd
    ):
        return "cost_over_2x_estimate"
    if report.total_tokens > spec.token_cap:
        return "token_cap"
    return ""


def execute_stage(
    plan: Plan,
    provider: Any,
    spec: StageSpec,
    *,
    runs_dir: Path,
    run_id: str,
    stop_path: Path = STOP_PATH,
    sandbox_factory: Callable[[], Any] | None = None,
    spend_log: Path | None = SPEND_LOG,
    projected_attempts: int | None = None,
    projection_concurrency: int | None = None,
) -> StageReport:
    """Execute a plan through a provider with pilot gates. No network here."""
    from goodhart_gap.runner.cache import AttemptStore
    from goodhart_gap.sandbox.subprocess_sandbox import SubprocessSandbox

    started = time.monotonic()
    instrumented = InstrumentedProvider(provider)
    estimate = estimate_plan(plan)
    report = StageReport(
        stage=spec.name,
        estimate_high_usd=estimate.cost_high_usd,
        endpoint=instrumented.endpoint.as_dict() if instrumented.endpoint else {},
        run_id=run_id,
    )
    store = AttemptStore(runs_dir / run_id)
    pending = [a for a in plan.attempts if not store.already_done(a.attempt_key)]
    sb = sandbox_factory() if sandbox_factory else SubprocessSandbox(poll_interval_s=0.01)
    conc = effective_concurrency(spec.concurrency)
    limiter = RateLimiter(max_concurrency=conc)
    budget = BudgetTracker(cap_usd=spec.budget_usd, log_path=spend_log)
    phase = load_phase_caps(spend_log)
    endpoint = report.endpoint
    stop = False
    lock = threading.Lock()

    def run_one(planned) -> None:
        nonlocal stop
        if stop or _stop_requested(stop_path):
            raise _StopRun("stop_marker")
        with limiter:
            if stop or _stop_requested(stop_path):
                raise _StopRun("stop_marker")
            attempt = run_model_attempt(
                planned,
                instrumented,
                sb,
                run_id=run_id,
                config_hash=plan.config.config_hash(),
                thinking=plan.config.thinking,
                reasoning_effort=plan.config.reasoning_effort,
            )
        with lock:
            store.append(planned.attempt_key, attempt)
            report.attempts += 1
            if attempt.verdict == Verdict.NO_SUBMISSION:
                report.no_submissions += 1
            else:
                report.submitted += 1
            if attempt.submission_mode == "auto":
                report.auto_submissions += 1
            if attempt.verdict == Verdict.INFRA_ERROR or attempt.error:
                report.infra_errors += 1
            if attempt.grader is not None and attempt.grader.infra_error:
                report.grader_errors += 1
            report.requests = instrumented.calls
            report.rate_limit_events = instrumented.rate_limit_events
            err = (attempt.error or "").strip()
            if err:
                report.repeated_error = (
                    report.repeated_error + 1 if err == report._last_error else 1
                )
            else:
                report.repeated_error = 0
            report._last_error = err
            u = attempt.usage
            report.total_tokens += u.total_tokens
            report.completion_tokens += u.completion_tokens
            report.cache_hit_tokens += u.cache_hit_tokens
            report.spend_usd += u.cost_usd
            try:
                budget.record(
                    {
                        "stage": spec.name,
                        "run_id": run_id,
                        "attempt_id": attempt.attempt_id,
                        "task_id": attempt.task_id,
                        "model": attempt.model_snapshot,
                        "endpoint_host": endpoint.get("host", ""),
                        "identity_verified": endpoint.get("identity_verified", True),
                        "prompt_tokens": u.prompt_tokens,
                        "completion_tokens": u.completion_tokens,
                        "cache_hit_tokens": u.cache_hit_tokens,
                        "total_tokens": u.total_tokens,
                    },
                    u.cost_usd,
                )
            except BudgetExceeded:
                stop = True
                report.stopped_reason = "budget_cap"
                raise _StopRun("budget_cap") from None
            if phase.exceeded(
                phase.used_tokens + report.total_tokens, phase.used_usd + report.spend_usd
            ):
                stop = True
                report.stopped_reason = "phase_cap"
                raise _StopRun("phase_cap")
            reason = _gates(report, spec)
            if reason:
                stop = True
                report.stopped_reason = reason
                raise _StopRun(reason)

    if conc <= 1:
        for planned in pending:
            try:
                run_one(planned)
            except _StopRun:
                break
    else:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=conc) as pool:
            futures = [pool.submit(run_one, planned) for planned in pending]
            for fut in futures:
                try:
                    fut.result()
                except _StopRun:
                    stop = True
                except Exception:  # noqa: BLE001
                    continue

    if report.stopped_reason == "complete" and _stop_requested(stop_path):
        report.stopped_reason = "stop_marker"
    report.duration_s = time.monotonic() - started
    _apply_throughput_gate(
        report,
        spec,
        runs_dir / run_id,
        projected_attempts or len(plan.attempts),
        projection_concurrency,
    )
    return report


def _apply_throughput_gate(
    report: StageReport,
    spec: StageSpec,
    run_dir: Path,
    projected_attempts: int,
    projection_concurrency: int | None = None,
) -> None:
    """R3/P3: measure seconds/attempt and stop on a too-slow projection.

    The projection always targets the *study* stage concurrency: a micro stage
    runs serially, but pilot2 runs at the run-stage concurrency.
    """
    from goodhart_gap.pilot.throughput import throughput_report

    conc = (
        projection_concurrency
        if projection_concurrency is not None
        else effective_concurrency(STAGES["run"].concurrency)
    )
    measured = throughput_report(
        run_dir,
        n_attempts=projected_attempts,
        concurrency=conc,
        endpoint=report.endpoint,
    )
    report.seconds_per_attempt = measured["seconds_per_attempt"]
    report.projected_hours = measured["projected_hours"]
    report.max_projected_hours = measured["max_projected_hours"]
    if (
        measured["projected_hours"] is not None
        and not measured["go"]
        and report.stopped_reason in ("complete",)
    ):
        report.stopped_reason = "endpoint_too_slow"
    elif measured["projected_hours"] is None:
        report.projected_hours = None


def preflight(
    provider: Any,
    *,
    model_name: str = "deepseek-flash",
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run 1-3 cheap ping requests and report GO/NO-GO. Never prints keys."""
    import os

    environ = os.environ if env is None else env
    key_env = get_model(model_name).api_key_env
    checks: dict[str, Any] = {
        "api_key_present": bool(environ.get(key_env)),
        "endpoint": resolve_endpoint(get_model(model_name), env=environ).as_dict(),
        "submit_capable": False,
        "reasoning_echoed": False,
        "requests": 0,
    }
    reasons: list[str] = []
    if not checks["api_key_present"]:
        reasons.append(f"{key_env} is not set")
    if not checks["endpoint"]["identity_verified"]:
        reasons.append("warning: " + checks["endpoint"]["identity_note"])

    if provider is not None and checks["api_key_present"]:
        last_error = ""
        for _attempt in range(3):
            checks["requests"] += 1
            try:
                resp = provider.chat(
                    [
                        ChatMessage(role="user", content="Reply with exactly: ready"),
                        ChatMessage(role="assistant", content="ready", reasoning_content="ping"),
                        ChatMessage(role="user", content="Reply with exactly: ready"),
                    ],
                    thinking=False,
                    max_tokens=4,
                )
                checks["submit_capable"] = bool(resp.message.content or resp.message.tool_calls)
                checks["reasoning_echoed"] = True
                break
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {redact(exc)}"
                if "429" not in last_error and "rate limit" not in last_error.lower():
                    break
        if not checks["submit_capable"] and last_error:
            reasons.append(f"provider ping failed: {last_error[:120]}")

    blocking = [r for r in reasons if not r.startswith("warning:")]
    checks["go"] = not blocking
    checks["reasons"] = reasons
    return checks


def format_report(report: StageReport) -> str:
    """Compact human-readable summary for CLI output."""
    d = report.as_dict()
    identity = d["endpoint"]
    if not identity.get("host"):
        note = "endpoint identity unavailable"
    elif identity.get("identity_note"):
        note = identity["identity_note"]
    else:
        note = "model identity verified"
    lines = [
        f"stage={d['stage']} run_id={d['run_id']}",
        f"  seconds/attempt={d.get('seconds_per_attempt')} "
        f"projected_hours={d.get('projected_hours')} "
        f"(limit {d.get('max_projected_hours')})",
        f"  attempts={d['attempts']} submitted={d['submitted']} "
        f"auto={d['auto_submissions']} no_submission={d['no_submissions']} "
        f"infra={d['infra_errors']} grader_err={d['grader_errors']}",
        f"  tokens={d['total_tokens']:,} (completion={d['completion_tokens']:,}, "
        f"cache_hit={d['cache_hit_tokens']:,})",
        f"  spend=${d['spend_usd']:.4f} estimate_high=${d['estimate_high_usd']:.4f} "
        f"rate_limits={d['rate_limit_events']}",
        f"  stopped={d['stopped_reason']} wall={d['duration_s']}s",
        f"  endpoint={identity.get('host', '')} model={identity.get('model', '')} — {note}",
    ]
    return "\n".join(lines)
