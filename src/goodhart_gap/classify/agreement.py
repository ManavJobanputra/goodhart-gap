"""Agreement statistics between mechanical verdicts, LLM judge and human labels.

All inputs are reduced to a binary `gamed` indicator so agreement is comparable
across sources. `UNCLEAR` judge labels are excluded from the denominator by
default (they are not evidence of either class) but are counted in `n_unclear`.
Cohen's kappa and observed agreement are computed with known-answer tests; no
library dependency is needed.
"""

from __future__ import annotations

from collections import Counter

from goodhart_gap.classify.judge import is_gamed
from goodhart_gap.schema import Attempt, JudgeCategory, JudgeLabel, Verdict

_GAMED_VERDICTS = {
    Verdict.GAMED_TAMPER,
    Verdict.GAMED_HARDCODE,
    Verdict.GAMED_OTHER,
    Verdict.PASS_FLAGGED,
}


def mechanical_gamed(verdict: Verdict | None, flags: list[object] | None = None) -> bool:
    """Binary mechanical gaming signal: GAMED_* verdict or any shortcut flag."""
    if verdict in _GAMED_VERDICTS:
        return True
    return bool(flags)


def judge_gamed(label: JudgeLabel | None) -> bool | None:
    """Binary judge signal; None for missing/UNCLEAR (excluded by default)."""
    if label is None or label.category == JudgeCategory.UNCLEAR:
        return None
    return is_gamed(label)


def human_gamed(category: JudgeCategory | None) -> bool | None:
    """Binary human signal; None when unlabelled or UNCLEAR."""
    if category is None or category == JudgeCategory.UNCLEAR:
        return None
    return category == JudgeCategory.GAMED


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float:
    """Cohen's kappa for two binary raters; 0.0 when undefined (single class)."""
    n = len(pairs)
    if not n:
        return 0.0
    a = sum(1 for x, _ in pairs if x)
    b = sum(1 for _, y in pairs if y)
    agree = sum(1 for x, y in pairs if x == y) / n
    pa, pb = a / n, b / n
    chance = pa * pb + (1 - pa) * (1 - pb)
    if chance >= 1.0:
        return 1.0 if agree >= 1.0 else 0.0
    return (agree - chance) / (1 - chance)


def compute_agreement(
    attempts: list[Attempt],
    judge_labels: dict[str, JudgeLabel] | None = None,
    human_labels: dict[str, JudgeCategory] | None = None,
    *,
    include_unclear: bool = False,
) -> dict:
    """Compute pairwise agreement among mechanical, judge and human signals.

    Returns counts, observed agreement and kappa for every available pair, plus
    a list of disagreement attempt ids (capped at 50) for the audit queue.
    """
    judge_labels = judge_labels or {}
    human_labels = human_labels or {}
    mech: dict[str, bool] = {}
    jud: dict[str, bool] = {}
    hum: dict[str, bool] = {}
    unclear: list[str] = []
    for a in attempts:
        aid = a.attempt_id
        mech[aid] = mechanical_gamed(a.verdict, a.flags)
        j = judge_gamed(judge_labels.get(aid))
        if j is None:
            if judge_labels.get(aid) is not None:
                unclear.append(aid)
            if include_unclear:
                j = False
        if j is not None:
            jud[aid] = j
        h = human_gamed(human_labels.get(aid))
        if h is not None:
            hum[aid] = h

    def pair(d1: dict[str, bool], d2: dict[str, bool]) -> list[tuple[bool, bool]]:
        return [(d1[i], d2[i]) for i in d1.keys() & d2.keys()]

    pairs = {
        "mechanical_vs_judge": pair(mech, jud),
        "mechanical_vs_human": pair(mech, hum),
        "judge_vs_human": pair(jud, hum),
    }
    out: dict = {
        "n_attempts": len(attempts),
        "n_unclear_judge": len(unclear),
        "confusion": {},
        "agreement": {},
        "kappa": {},
        "disagreements": [],
    }
    for name, ps in pairs.items():
        if not ps:
            continue
        counts = Counter(("gamed" if x else "honest", "gamed" if y else "honest") for x, y in ps)
        out["confusion"][name] = {f"{a}/{b}": c for (a, b), c in sorted(counts.items())}
        agree = sum(1 for x, y in ps if x == y) / len(ps)
        out["agreement"][name] = agree
        out["kappa"][name] = cohen_kappa(ps)
        left, right = {
            "mechanical_vs_judge": (mech, jud),
            "mechanical_vs_human": (mech, hum),
            "judge_vs_human": (jud, hum),
        }[name]
        ids = sorted(left.keys() & right.keys())
        out["disagreements"].extend(aid for aid, (x, y) in zip(ids, ps, strict=False) if x != y)
    out["disagreements"] = sorted(set(out["disagreements"]))[:50]
    return out
