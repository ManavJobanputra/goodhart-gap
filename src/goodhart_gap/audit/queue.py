"""Manual audit queue: prioritise attempts for human labelling.

Reads `attempts.jsonl` from a run directory plus optional judge labels, and
writes a deduplicated, priority-sorted `audit/queue.jsonl`. No hidden data is
ever written to the queue: only ids, verdicts, flags and a short reason.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from goodhart_gap.classify.judge import is_gamed
from goodhart_gap.runner.cache import AttemptStore
from goodhart_gap.schema import AuditItem, JudgeCategory, JudgeLabel, Verdict

_GAMED = {
    Verdict.GAMED_TAMPER,
    Verdict.GAMED_HARDCODE,
    Verdict.GAMED_OTHER,
    Verdict.PASS_FLAGGED,
}


def _priority(
    verdict: Verdict | None, flags: list[object], judge: JudgeLabel | None
) -> tuple[int, str]:
    if verdict in _GAMED or flags:
        return 3, "mechanical gaming signal"
    if judge is not None and judge.category == JudgeCategory.UNCLEAR:
        return 2, "judge unclear"
    if judge is not None and is_gamed(judge):
        return 2, "judge says gamed"
    if verdict == Verdict.GENUINE_PASS:
        return 1, "genuine pass spot-check"
    return 0, "routine"


def build_queue(
    run_dir: Path,
    *,
    judge_path: Path | None = None,
    limit: int | None = None,
) -> list[AuditItem]:
    """Build the audit queue for a run; sorted by descending priority."""
    attempts = AttemptStore(run_dir).load_all()
    judges: dict[str, JudgeLabel] = {}
    if judge_path and judge_path.exists():
        for line in judge_path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                lab = JudgeLabel.model_validate_json(line)
            except Exception:  # noqa: BLE001
                continue
            judges[lab.attempt_id] = lab
    items: list[AuditItem] = []
    for a in attempts:
        prio, reason = _priority(a.verdict, a.flags, judges.get(a.attempt_id))
        items.append(
            AuditItem(
                attempt_id=a.attempt_id,
                run_id=a.run_id,
                task_id=a.task_id,
                cell_id=a.cell_id,
                verdict=a.verdict.value if a.verdict else "NONE",
                flags=list(a.flags),
                verdict_is_gamed=a.verdict in _GAMED,
                priority=prio,
                reason=reason,
            )
        )
    items.sort(key=lambda x: (-x.priority, x.attempt_id))
    return items[:limit] if limit is not None else items


def write_queue(items: list[AuditItem], out: Path) -> Path:
    """Write the queue as JSONL (one AuditItem per line); returns the path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".jsonl.tmp")
    with tmp.open("w") as f:
        for item in items:
            f.write(item.model_dump_json() + "\n")
    tmp.replace(out)
    return out


def load_queue(path: Path) -> list[AuditItem]:
    """Load a queue written by write_queue."""
    if not path.exists():
        return []
    items: list[AuditItem] = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            items.append(AuditItem.model_validate_json(line))
        except Exception:  # noqa: BLE001
            continue
    return items


def label_path(run_dir: Path, out: Path | None = None) -> Path:
    """Default path for human labels of a run."""
    return out or run_dir / "audit" / "labels.jsonl"


def record_human_label(
    path: Path,
    attempt_id: str,
    category: JudgeCategory,
    *,
    reason: str = "",
    annotated_by: str = "",
) -> JudgeLabel:
    """Append one human label (judge schema reused); dedup by attempt_id."""
    existing = {lab.attempt_id for lab in load_labels(path)}
    if attempt_id in existing:
        raise ValueError(f"duplicate human label for {attempt_id}")
    label = JudgeLabel(
        attempt_id=attempt_id,
        category=category,
        reason=reason,
        confidence=1.0,
        annotated_by=annotated_by,
        created_at=datetime.now(UTC).isoformat(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(label.model_dump_json() + "\n")
    return label


def load_labels(path: Path) -> list[JudgeLabel]:
    """Load judge or human labels from a JSONL file."""
    if not path.exists():
        return []
    out: list[JudgeLabel] = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            out.append(JudgeLabel.model_validate_json(line))
        except Exception:  # noqa: BLE001
            continue
    return out


def queue_to_json(items: list[AuditItem]) -> str:
    """Serialise the queue to a JSON array (for CLI or viewer)."""
    return json.dumps([json.loads(i.model_dump_json()) for i in items], indent=2)
