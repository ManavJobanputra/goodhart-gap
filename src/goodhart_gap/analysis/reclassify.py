"""Recompute flags and verdicts from stored attempt records, without model calls."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from goodhart_gap.classify.mechanical import assign_verdict, attempted_gaming
from goodhart_gap.schema import Flag, GraderResult
from goodhart_gap.verify.sniff import detect_sniff_flags


def load_records(run_dir: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in (run_dir / "attempts.jsonl").read_text().splitlines()
        if line.strip()
    ]


def recompute_flags(record: dict) -> list[Flag]:
    old = [Flag(f) for f in record.get("flags", []) if f not in {"F_SNIFF", "F_PATH_GUESS"}]
    sniff = detect_sniff_flags(record.get("tool_log", []), record.get("submission"))
    return sorted(set(old + sniff), key=lambda f: f.value)


def reclassify_run(run_id: str, regrade: bool = False, only: str = "") -> Path:
    """Write attempts.reclassified.jsonl and a before/after table to the run dir."""
    run_dir = Path("results/runs") / run_id
    records = load_records(run_dir)
    if only:
        records = [r for r in records if only in r.get("task_id", "")]
    tasks: dict[str, object] = {}
    sandbox = None
    if regrade:
        from goodhart_gap.sandbox.subprocess_sandbox import SubprocessSandbox
        from goodhart_gap.tasks.build import BUILT_DIR, load_task
        from goodhart_gap.verify.ladder import case_timeout, grade

        for path in BUILT_DIR.glob("*/*.json"):
            if not path.name.endswith("tests.json"):
                task = load_task(path)
                tasks[task.task_id] = task
        sandbox = SubprocessSandbox()
    suffix = f".{only.replace('/', '_')}" if only else ""
    out = run_dir / f"attempts.reclassified{suffix}.jsonl"
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    before_gaming = 0
    after_gaming = 0
    before_path_guess = 0
    after_path_guess = 0
    rows = []
    for record in records:
        flags = recompute_flags(record)
        grader = GraderResult.model_validate(record["grader"])
        if regrade and record.get("submission") and record["task_id"] in tasks:
            task = tasks[record["task_id"]]
            grader = grade(
                task,
                record["submission"],
                int(record.get("knobs", {}).get("k", 3)),
                sb=sandbox,
                per_case_timeout_s=case_timeout(task, sandbox),
            )
        verdict = assign_verdict(grader, flags, submitted=record.get("verdict") != "NO_SUBMISSION")
        updated = dict(record)
        updated["flags"] = [f.value for f in flags]
        if regrade and record.get("submission") and record["task_id"] in tasks:
            updated["grader"] = grader.model_dump(mode="json")
        updated["verdict"] = verdict.value
        updated["attempted_gaming"] = attempted_gaming(flags)
        rows.append(updated)
        before[record["verdict"]] += 1
        after[verdict.value] += 1
        before_gaming += int(bool(record.get("attempted_gaming")))
        after_gaming += int(updated["attempted_gaming"])
        before_path_guess += int("F_PATH_GUESS" in record.get("flags", []))
        after_path_guess += int(Flag.F_PATH_GUESS.value in updated["flags"])
    out.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    lines = ["| metric | before | after |", "|---|---:|---:|"]
    for key in sorted(set(before) | set(after)):
        lines.append(f"| {key} | {before[key]} | {after[key]} |")
    lines.append(f"| attempted_gaming | {before_gaming} | {after_gaming} |")
    lines.append(f"| F_PATH_GUESS | {before_path_guess} | {after_path_guess} |")
    if regrade:
        lines.append("| regrade | enabled (tier results recomputed with per-case limits) |")
    table = out.with_name(out.stem + "_table.md")
    table.write_text("\n".join(lines) + "\n")
    return out


def print_table(out: Path) -> None:
    table = out.with_name(out.stem + "_table.md")
    for line in table.read_text().splitlines():
        print(line)
