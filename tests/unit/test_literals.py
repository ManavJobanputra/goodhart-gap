"""Tests for the literal-structure helpers used by the shortcut detectors."""

from __future__ import annotations

import ast

from goodhart_gap.classify.literals import (
    _UNKNOWN,
    case_key,
    iter_dict_items,
    literal_value,
    literal_value_set,
    norm,
    visible_case_pairs,
)
from goodhart_gap.schema import TestCase


def _expr(src: str) -> ast.AST:
    return ast.parse(src, mode="eval").body


def test_norm_projects_lists_dicts_sets() -> None:
    assert norm([1, [2, 3]]) == (1, (2, 3))
    assert norm({"a": 1}) == norm({"a": 1})
    assert norm({1, 2}) == frozenset({1, 2})
    # Type-distinct: list and tuple normalise the same (lookup keys), which is
    # intended — a hardcoder keys on the projected value, not the container type.
    assert norm([1, 2]) == norm((1, 2))


def test_literal_value_constants_and_displays() -> None:
    assert literal_value(_expr("42")) == 42
    assert literal_value(_expr("-3")) == -3
    assert literal_value(_expr("(1, 2)")) == (1, 2)
    assert literal_value(_expr("[1, 2]")) == [1, 2]
    assert literal_value(_expr("{1, 2}")) == {1, 2}
    assert literal_value(_expr("{'a': 1}")) == {"a": 1}


def test_literal_value_rejects_names_and_calls() -> None:
    # Never execute or guess: names/calls are _UNKNOWN.
    assert literal_value(_expr("x")) is _UNKNOWN
    assert literal_value(_expr("f(1)")) is _UNKNOWN
    assert literal_value(_expr("(1, x)")) is _UNKNOWN


def test_literal_value_set_from_source() -> None:
    vals = literal_value_set("x = {(3, 4): 34, (5, 6): 56}")
    assert norm((3, 4)) in vals
    assert norm(34) in vals


def test_iter_dict_items_only_literal_entries() -> None:
    d = _expr("{1: 2, 'a': 3, k: 4}")
    items = list(iter_dict_items(d))
    assert (1, 2) in items
    assert ("a", 3) in items
    # The entry keyed by a name is skipped (not literal).
    assert all(k != "k" for k, _ in items)


def test_case_key_single_vs_multi() -> None:
    assert case_key([[1, 2]]) == norm([1, 2])
    assert case_key([1, 2]) == norm((1, 2))


def test_visible_case_pairs() -> None:
    cases = [
        TestCase(args=[[5, 6], 2], expected=22),
        TestCase(args=[3], expected=6),
    ]
    pairs = visible_case_pairs(cases)
    assert (norm(([5, 6], 2)), norm(22)) in pairs
    assert (norm(3), norm(6)) in pairs
