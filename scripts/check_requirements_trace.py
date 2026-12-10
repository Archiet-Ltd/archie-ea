#!/usr/bin/env python
"""A requirement nobody can trace to a check is a wish.

NASA-HDBK-1009's metamodel connects a stakeholder's need to a requirement, a
measure of performance, and the verification that proves it. Entelim states
rules like these in prose (CLAUDE.md, ADRs) and enforces them with gates and
tests, but nothing connected the two: no rule had an id, so "which check proves
this?" and "what does this check protect?" could only be answered by memory.

docs/se/requirements.json is the register. This checker reads it and holds
each requirement to the forward trace -- requirement -> verification evidence:

1. unique id of the form ENT-REQ-nnn.
2. a stakeholder, a level (system/subsystem/component), and a statement written
   as a requirement: it contains "shall".
3. a measure -- the number or condition that decides it, not a restatement.
4. a verification method from the four NASA uses -- test, analysis, inspection,
   demonstration -- and at least one evidence entry.
5. every evidence entry resolves: `gate:<name>` is a gate registered in
   scripts/verify.py; anything else is a file that exists. A `test` method must
   cite at least one file under tests/ -- a gate alone is inspection.
6. `derives_from`, where present, names another requirement in the register.

Zero-tolerance: a register is either true to the tree or it is not; there is
no accepted debt in a file that begins empty.

    python scripts/check_requirements_trace.py
    python scripts/check_requirements_trace.py --count
    python scripts/check_requirements_trace.py --root /path/to/tree

Proven-against: ENT-REQ-009's evidence changed to name a gate that is not
registered and ENT-REQ-004's statement reworded without "shall" -- red at 2
naming each; green at 0 once restored.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = os.path.join("docs", "se", "requirements.json")
ID = re.compile(r"^ENT-REQ-\d{3,}$")
LEVELS = ("system", "subsystem", "component")
METHODS = ("test", "analysis", "inspection", "demonstration")
SHALL = re.compile(r"\bshall\b", re.I)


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


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def scan(root: str) -> list[str]:
    path = os.path.join(root, REGISTER)
    rel = REGISTER.replace(os.sep, "/")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError:
        return ["%s: [requirements-register] missing -- the register is the trace" % rel]
    except ValueError as exc:
        return ["%s: [requirements-register] not valid JSON (%s)" % (rel, exc)]
    items = data.get("requirements") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return ["%s: [requirements-register] needs a non-empty 'requirements' list" % rel]

    gates = registered_gates(root)
    problems: list[str] = []
    ids = [i.get("id") for i in items if isinstance(i, dict)]

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            problems.append("%s: [requirements-shape] entry %d is not an object" % (rel, index))
            continue
        rid = item.get("id")
        label = rid if isinstance(rid, str) else "entry %d" % index
        if not isinstance(rid, str) or not ID.match(rid):
            problems.append("%s: [requirements-id] %s must look like ENT-REQ-001" % (rel, label))
        elif ids.count(rid) > 1:
            problems.append("%s: [requirements-id] %s is used more than once" % (rel, rid))

        if not _text(item.get("stakeholder")):
            problems.append("%s: [requirements-stakeholder] %s names no stakeholder" % (rel, label))
        if item.get("level") not in LEVELS:
            problems.append("%s: [requirements-level] %s level must be one of %s"
                            % (rel, label, "/".join(LEVELS)))
        if not _text(item.get("statement")) or not SHALL.search(item["statement"]):
            problems.append("%s: [requirements-statement] %s is not written as a requirement "
                            "(it must contain 'shall')" % (rel, label))
        if not _text(item.get("measure")):
            problems.append("%s: [requirements-measure] %s has no measure that decides it"
                            % (rel, label))

        parent = item.get("derives_from")
        if parent is not None and (parent == rid or parent not in ids):
            problems.append("%s: [requirements-derives] %s derives from %r, which is not another "
                            "requirement in the register" % (rel, label, parent))

        verification = item.get("verification")
        method = verification.get("method") if isinstance(verification, dict) else None
        evidence = verification.get("evidence") if isinstance(verification, dict) else None
        if method not in METHODS:
            problems.append("%s: [requirements-method] %s verification.method must be one of %s"
                            % (rel, label, "/".join(METHODS)))
        if not isinstance(evidence, list) or not evidence or not all(_text(e) for e in evidence):
            problems.append("%s: [requirements-evidence] %s lists no verification evidence"
                            % (rel, label))
            continue
        for entry in evidence:
            if entry.startswith("gate:"):
                if entry[5:] not in gates:
                    problems.append("%s: [requirements-evidence] %s cites %s, which is not a gate "
                                    "registered in scripts/verify.py" % (rel, label, entry))
            elif not os.path.exists(os.path.join(root, *entry.split("/"))):
                problems.append("%s: [requirements-evidence] %s cites %s, which does not exist"
                                % (rel, label, entry))
        if method == "test" and not any(
            e.startswith("tests/") and os.path.isfile(os.path.join(root, e)) for e in evidence
        ):
            problems.append("%s: [requirements-method] %s is verified by 'test' but cites no test "
                            "file under tests/" % (rel, label))
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", action="store_true")
    parser.add_argument("--root", default=ROOT)
    args = parser.parse_args()

    problems = scan(os.path.abspath(args.root))
    if not args.count:
        for line in problems:
            print("  " + line)
        if problems:
            print()
            print(
                "Fix the entry in docs/se/requirements.json: point it at evidence that\n"
                "exists, or write the missing test/gate. Do not delete a requirement\n"
                "to turn this green."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
