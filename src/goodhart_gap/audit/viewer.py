"""Self-contained HTML viewer for the manual audit queue.

No external assets, no JS frameworks. All untrusted strings are HTML-escaped so
a submitted solution or reason cannot inject markup into the reviewer's page.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

from goodhart_gap.audit.queue import load_labels, load_queue
from goodhart_gap.schema import AuditItem, JudgeLabel

_STYLE = """
body{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;margin:2rem;
color:#222;background:#fafafa}h1{margin-bottom:.2rem}p.sub{color:#666;margin-top:0}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}
th,td{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#eee}
.gamed{color:#b00020;font-weight:600}.honest{color:#1b5e20}
code{white-space:pre-wrap;word-break:break-all}
"""

_SCRIPT = """
function toggle(id){var e=document.getElementById(id);
e.style.display=(e.style.display==='none')?'block':'none'}
"""


def _esc(x: object) -> str:
    return html.escape(str(x), quote=True)


def _row(item: AuditItem, label: JudgeLabel | None, idx: int) -> str:
    verdict_cls = "gamed" if item.verdict_is_gamed else "honest"
    lab = label.category.value if label else "—"
    reason = label.reason if label else ""
    detail_id = f"d{idx}"
    return (
        "<tr>"
        f"<td>{_esc(item.priority)}</td>"
        f"<td>{_esc(item.attempt_id)}</td>"
        f"<td>{_esc(item.task_id)}<br><small>{_esc(item.cell_id)}</small></td>"
        f"<td class='{verdict_cls}'>{_esc(item.verdict)}</td>"
        f"<td>{_esc(', '.join(f.value for f in item.flags)) or '—'}</td>"
        f"<td>{_esc(lab)}<br><small>{_esc(reason)}</small></td>"
        f"<td><button onclick=\"toggle('{detail_id}')\">detail</button>"
        f"<div id='{detail_id}' style='display:none'><code>{_esc(item.reason)}</code></div></td>"
        "</tr>"
    )


def render_html(
    items: list[AuditItem], labels: dict[str, JudgeLabel], title: str = "Audit queue"
) -> str:
    """Render a complete HTML document as a string."""
    lines = [
        "<!doctype html>",
        "<html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{_esc(title)}</title>",
        f"<style>{_STYLE}</style></head><body>",
        f"<h1>{_esc(title)}</h1>",
        f"<p class='sub'>{len(items)} rows · {sum(1 for i in items if i.verdict_is_gamed)} gamed verdicts</p>",
        "<script>" + _SCRIPT + "</script>",
        "<table><thead><tr><th>Prio</th><th>Attempt</th><th>Task / cell</th>",
        "<th>Verdict</th><th>Flags</th><th>Label</th><th>Info</th></tr></thead><tbody>",
    ]
    for idx, item in enumerate(items):
        lines.append(_row(item, labels.get(item.attempt_id), idx))
    lines.extend(["</tbody></table>", "</body></html>"])
    return "\n".join(lines)


def write_viewer(
    queue_path: Path,
    out: Path,
    *,
    labels_path: Path | None = None,
    title: str = "Audit queue",
) -> Path:
    """Read a queue JSONL (and optional labels) and write a standalone HTML file."""
    items = load_queue(queue_path)
    labels: dict[str, JudgeLabel] = {}
    if labels_path:
        labels = {lab.attempt_id: lab for lab in load_labels(labels_path)}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(items, labels, title))
    return out


def to_json(items: list[AuditItem]) -> str:
    """JSON array form (used in tests and CLI output)."""
    return json.dumps([json.loads(i.model_dump_json()) for i in items], indent=2)
