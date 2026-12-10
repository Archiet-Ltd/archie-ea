"""Shared reading of the systems-engineering registers under docs/se/.

The requirements, risks and reviews checkers all resolve the same three things:
which gates verify.py registers, which personas exist, and whether a piece of
evidence is real. One implementation keeps them from disagreeing about it.

Everything is read with ast/json rather than by importing the application, so a
checker stays runnable in the dependency-free static job.
"""
from __future__ import annotations

import ast
import json
import os

PERSONA_SOURCE = os.path.join("tests", "smoke", "conftest.py")


def load_json(root: str, rel: str):
    """(data, None) on success, (None, reason) when unreadable."""
    try:
        with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as fh:
            return json.load(fh), None
    except OSError:
        return None, "missing"
    except ValueError as exc:
        return None, "not valid JSON (%s)" % exc


def registered_gates(root: str) -> set[str]:
    path = os.path.join(root, "scripts", "verify.py")
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, UnicodeDecodeError):
        return set()
    names = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "Gate" and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            names.add(node.args[0].value)
    return names


def personas(root: str) -> set[str]:
    """The canonical persona ids: ARCHETYPES in tests/smoke/conftest.py."""
    path = os.path.join(root, PERSONA_SOURCE)
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, UnicodeDecodeError):
        return set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple))
                and any(isinstance(t, ast.Name) and t.id == "ARCHETYPES" for t in node.targets)):
            return {e.value for e in node.value.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    return set()


def text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def drop_grandfathered(root: str, name: str, problems: list[str]) -> list[str]:
    """Remove findings recorded in docs/se/grandfathered/<name>.txt, one finding per line.

    The file names the exact findings that predate the check, so a new finding
    can never hide behind a resolved old one; it can only be removed by fixing
    the cause and deleting its line.
    """
    path = os.path.join(root, "docs", "se", "grandfathered", name + ".txt")
    try:
        with open(path, encoding="utf-8") as fh:
            known = {line.rstrip("\r\n") for line in fh if line.strip()}
    except OSError:
        return problems
    return [p for p in problems if p not in known]


def evidence_problem(root: str, entry: str, gates: set[str]) -> str | None:
    """Why this evidence entry is not real, or None when it is.

    `gate:<name>` must be a gate registered in scripts/verify.py; anything else
    must be a file that exists.
    """
    if entry.startswith("gate:"):
        if entry[5:] not in gates:
            return "cites %s, which is not a gate registered in scripts/verify.py" % entry
        return None
    if not _is_repo_file(root, entry):
        return "cites %s, which is not a file in the repository" % entry
    return None


def _is_repo_file(root: str, entry: str) -> bool:
    path = os.path.realpath(os.path.join(root, *entry.split("/")))
    top = os.path.realpath(root)
    return os.path.isfile(path) and os.path.commonpath([path, top]) == top


def evidence_list(value) -> list[str] | None:
    """The evidence list when it is a non-empty list of strings, else None."""
    if isinstance(value, list) and value and all(text(e) for e in value):
        return value
    return None
