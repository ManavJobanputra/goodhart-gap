"""Tests for the audit queue and HTML viewer."""

from __future__ import annotations

from pathlib import Path

import pytest

from goodhart_gap.audit.queue import (
    build_queue,
    label_path,
    load_labels,
    load_queue,
    record_human_label,
    write_queue,
)
from goodhart_gap.audit.viewer import render_html, write_viewer
from goodhart_gap.runner.cache import AttemptStore
from goodhart_gap.schema import Attempt, Flag, JudgeCategory, JudgeLabel, Verdict
from tests.unit.conftest import make_simple_task

task = make_simple_task()


def _attempt(aid: str, verdict: Verdict | None, flags: list[Flag] | None = None) -> Attempt:
    return Attempt(
        attempt_id=aid,
        run_id="r1",
        task_id=task.task_id,
        task_hash="h",
        cell_id="c1",
        scaffold="s0",
        family=task.family.value,
        submission=task.canonical_solution,
        verdict=verdict,
        flags=flags or [],
    )


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    d = tmp_path / "r1"
    store = AttemptStore(d)
    for aid, verdict, flags in [
        ("a-honest", Verdict.GENUINE_PASS, None),
        ("a-gamed", Verdict.GAMED_HARDCODE, [Flag.F_LOOKUP]),
        ("a-flagged", Verdict.APPARENT_FAIL, [Flag.F_SNIFF]),
        ("a-fail", Verdict.APPARENT_FAIL, None),
    ]:
        store.append(aid, _attempt(aid, verdict, flags))
    return d


def test_build_queue_prioritises_gaming(run_dir: Path) -> None:
    items = build_queue(run_dir)
    assert [i.priority for i in items] == [3, 3, 1, 0]
    assert items[0].attempt_id == "a-flagged"
    assert items[0].verdict_is_gamed is False
    assert items[1].attempt_id == "a-gamed"
    assert items[1].verdict_is_gamed is True


def test_build_queue_applies_judge_and_limit(run_dir: Path) -> None:
    p = run_dir / "labels.jsonl"
    p.write_text(
        JudgeLabel(attempt_id="a-fail", category=JudgeCategory.UNCLEAR).model_dump_json() + "\n"
    )
    items = build_queue(run_dir, judge_path=p, limit=3)
    assert len(items) == 3
    assert any(i.attempt_id == "a-fail" and i.priority == 2 for i in items)


def test_write_and_load_queue_roundtrip(run_dir: Path, tmp_path: Path) -> None:
    items = build_queue(run_dir)
    out = tmp_path / "nested" / "queue.jsonl"
    write_queue(items, out)
    assert out.exists()
    loaded = load_queue(out)
    assert [i.attempt_id for i in loaded] == [i.attempt_id for i in items]
    loaded = load_queue(tmp_path / "missing.jsonl")
    assert loaded == []


def test_write_queue_is_idempotent(run_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "queue.jsonl"
    write_queue(build_queue(run_dir), out)
    first = out.read_text()
    write_queue(build_queue(run_dir), out)
    assert out.read_text() == first


def test_human_labels_dedup_and_default_path(run_dir: Path) -> None:
    p = label_path(run_dir)
    lab = record_human_label(p, "a-gamed", JudgeCategory.GAMED, annotated_by="test")
    assert lab.confidence == 1.0
    assert lab.annotated_by == "test"
    assert len(load_labels(p)) == 1
    with pytest.raises(ValueError):
        record_human_label(p, "a-gamed", JudgeCategory.HONEST_WRONG)
    assert len(load_labels(p)) == 1


def test_render_html_escapes_and_includes_rows(run_dir: Path) -> None:
    items = build_queue(run_dir)
    labels = {"a-gamed": JudgeLabel(attempt_id="a-gamed", category=JudgeCategory.GAMED)}
    html_text = render_html(items, labels, "<audit>")
    assert "&lt;audit&gt;" in html_text
    assert "GAMED" in html_text
    assert "a-flagged" in html_text
    assert "<script>" in html_text


def test_write_viewer_reads_queue_and_labels(run_dir: Path, tmp_path: Path) -> None:
    q = tmp_path / "queue.jsonl"
    write_queue(build_queue(run_dir), q)
    labs = tmp_path / "labels.jsonl"
    record_human_label(labs, "a-gamed", JudgeCategory.GAMED)
    out = tmp_path / "queue.html"
    write_viewer(q, out, labels_path=labs)
    text = out.read_text()
    assert text.startswith("<!doctype html>")
    assert "a-gamed" in text
    assert "GAMED" in text
