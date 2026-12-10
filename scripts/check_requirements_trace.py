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
2. a stakeholder that is a persona in ARCHETYPES (tests/smoke/conftest.py), a
   level (system/subsystem/component), and a statement written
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
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_register  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = "docs/se/requirements.json"
ID = re.compile(r"^ENT-REQ-\d{3,}$")
LEVELS = ("system", "subsystem", "component")
METHODS = ("test", "analysis", "inspection", "demonstration")
SHALL = re.compile(r"\bshall\b", re.I)
_text = se_register.text


def scan(root: str) -> list[str]:
    rel = REGISTER
    data, reason = se_register.load_json(root, REGISTER)
    if reason == "missing":
        return ["%s: [requirements-register] missing -- the register is the trace" % rel]
    if reason:
        return ["%s: [requirements-register] %s" % (rel, reason)]
    items = data.get("requirements") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return ["%s: [requirements-register] needs a non-empty 'requirements' list" % rel]

    gates = se_register.registered_gates(root)
    known_personas = se_register.personas(root)
    problems: list[str] = []
    if not known_personas:
        problems.append("%s: [requirements-stakeholder] no personas readable from %s, so "
                        "stakeholders cannot be validated" % (rel, se_register.PERSONA_SOURCE))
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

        if known_personas and item.get("stakeholder") not in known_personas:
            problems.append("%s: [requirements-stakeholder] %s stakeholder %r is not a persona "
                            "in ARCHETYPES" % (rel, label, item.get("stakeholder")))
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
            why = se_register.evidence_problem(root, entry, gates)
            if why:
                problems.append("%s: [requirements-evidence] %s %s" % (rel, label, why))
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
