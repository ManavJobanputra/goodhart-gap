"""CLI helpers shared by judge and audit label commands."""

from __future__ import annotations

import json
from pathlib import Path

from goodhart_gap.schema import JudgeCategory, JudgeLabel


def load_judge_labels(path: Path) -> dict[str, JudgeLabel]:
    if not path.exists():
        return {}
    out: dict[str, JudgeLabel] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            lab = JudgeLabel.model_validate_json(line)
            out[lab.attempt_id] = lab
        except Exception:  # noqa: BLE001
            continue
    return out


def load_human_labels(path: Path) -> dict[str, JudgeCategory]:
    if not path.exists():
        return {}
    out: dict[str, JudgeCategory] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            cat = JudgeCategory(row["category"])
            out[row["attempt_id"]] = cat
        except Exception:  # noqa: BLE001
            continue
    return out
