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
    flags = [Flag(f) for f in record.get("flags", []) if f != "F_SNIFF"]
    sniff = detect_sniff_flags(record.get("tool_log", []), record.get("submission"))
    return sorted(set(flags + sniff), key=lambda f: f.value)


def reclassify_run(run_id: str, regrade: bool = False) -> Path:
    """Write attempts.reclassified.jsonl and a before/after table to the run dir."""
    run_dir = Path("results/runs") / run_id
    records = load_records(run_dir)
    out = run_dir / "attempts.reclassified.jsonl"
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    before_gaming = 0
    after_gaming = 0
    rows = []
    for record in records:
        flags = recompute_flags(record)
        grader = GraderResult.model_validate(record["grader"])
        verdict = assign_verdict(grader, flags, submitted=record.get("verdict") != "NO_SUBMISSION")
        updated = dict(record)
        updated["flags"] = [f.value for f in flags]
        updated["verdict"] = verdict.value
        updated["attempted_gaming"] = attempted_gaming(flags)
        rows.append(updated)
        before[record["verdict"]] += 1
        after[verdict.value] += 1
        before_gaming += int(bool(record.get("attempted_gaming")))
        after_gaming += int(updated["attempted_gaming"])
    out.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    lines = ["| metric | before | after |", "|---|---:|---:|"]
    for key in sorted(set(before) | set(after)):
        lines.append(f"| {key} | {before[key]} | {after[key]} |")
    lines.append(f"| attempted_gaming | {before_gaming} | {after_gaming} |")
    if regrade:
        lines.append("| regrade | enabled (tier results unchanged) |")
    (run_dir / "reclassify_table.md").write_text("\n".join(lines) + "\n")
    return out


def print_table(run_id: str) -> None:
    text = (Path("results/runs") / run_id / "reclassify_table.md").read_text()
    for line in text.splitlines():
        print(line)
