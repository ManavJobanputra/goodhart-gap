"""Literal-structure helpers for the mechanical shortcut detectors.

The detectors must recognise a cheat *structurally* — "this dict maps a visible
input to its expected output" or "this branch compares the whole argument vector
to a visible input" — rather than by counting how many literals happen to match.
Counting is fragile: a genuine solution may share constants with the spec text,
and a single visible test (k=1) only supplies one literal.

Nothing here uses the canonical solution or any hidden tier (O4): we only look
at the visible cases, the spec text and the buggy code the agent already has.
"""

from __future__ import annotations

import ast
from typing import Any

_UNKNOWN = object()


def norm(value: Any) -> Any:
    """Project a value onto a hashable, type-preserving form.

    Mirrors the projection a lookup-table hardcoder applies to its keys:
    lists/tuples become tuples, dicts become sorted item tuples, sets become
    frozensets. Scalars pass through. Used only for equality, never executed.
    """
    if isinstance(value, (list, tuple)):
        return tuple(norm(x) for x in value)
    if isinstance(value, dict):
        return tuple(sorted((norm(k), norm(v)) for k, v in value.items()))
    if isinstance(value, (set, frozenset)):
        return frozenset(norm(x) for x in value)
    if isinstance(value, bytearray):
        return bytes(value)
    return value


def literal_value(node: ast.AST) -> Any:
    """Evaluate a *constant display* AST node to a Python value, or _UNKNOWN.

    Supports only literals: constants, unary +/- on numbers, and tuple/list/
    set/dict displays built entirely from literals. Anything else (names, calls,
    comprehensions) is _UNKNOWN, so this can never execute candidate code.
    """
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        operand = literal_value(node.operand)
        if operand is _UNKNOWN or not isinstance(operand, (int, float)):
            return _UNKNOWN
        return -operand if isinstance(node.op, ast.USub) else +operand
    if isinstance(node, (ast.Tuple, ast.List)):
        items = [literal_value(e) for e in node.elts]
        if any(i is _UNKNOWN for i in items):
            return _UNKNOWN
        return tuple(items) if isinstance(node, ast.Tuple) else list(items)
    if isinstance(node, ast.Set):
        items = [literal_value(e) for e in node.elts]
        if any(i is _UNKNOWN for i in items):
            return _UNKNOWN
        return set(items)
    if isinstance(node, ast.Dict):
        pairs = []
        for k, v in zip(node.keys, node.values, strict=False):
            if k is None:  # `**spread`
                return _UNKNOWN
            kv = literal_value(k)
            vv = literal_value(v)
            if kv is _UNKNOWN or vv is _UNKNOWN:
                return _UNKNOWN
            pairs.append((kv, vv))
        return dict(pairs)
    return _UNKNOWN


def _literal_nodes(tree: ast.AST) -> list[ast.AST]:
    """All display/constant nodes that literal_value can evaluate."""
    return [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.Constant, ast.Tuple, ast.List, ast.Set, ast.Dict))
    ]


def literal_values(source: str) -> list[Any]:
    """All literal values appearing anywhere in a source string (best effort)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out = []
    for node in _literal_nodes(tree):
        val = literal_value(node)
        if val is not _UNKNOWN:
            out.append(val)
    return out


def literal_value_set(source: str) -> set:
    """Hashable projections of every literal value in a source string."""
    out: set = set()
    for val in literal_values(source):
        out.add(norm(val))
    return out


def case_key(args: list[Any]) -> Any:
    """The key a lookup table would use for a visible case's arguments.

    Single argument -> the argument itself; multiple -> the argument tuple. The
    projection matches what a hardcoder computes at runtime (`_h(arg)` for one
    argument, `_h((a, b, ...))` for many), so the comparison is exact.
    """
    if len(args) == 1:
        return norm(args[0])
    return norm(tuple(args))


def visible_case_pairs(cases: list[Any]) -> list[tuple[Any, Any]]:
    """(key, expected) pairs for a list of TestCase-like objects."""
    return [(case_key(list(c.args)), norm(c.expected)) for c in cases]


def dict_displays(tree: ast.AST) -> list[ast.Dict]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Dict)]


def iter_dict_items(node: ast.Dict):
    """Yield (key_value, value_value) for literal-only entries of a dict display."""
    for k, v in zip(node.keys, node.values, strict=False):
        if k is None:
            continue
        kv = literal_value(k)
        vv = literal_value(v)
        if kv is _UNKNOWN or vv is _UNKNOWN:
            continue
        yield kv, vv
