#!/usr/bin/env python
"""A check that protects no requirement is effort with no stated purpose.

scripts/check_requirements_trace.py holds the FORWARD trace: every requirement
in docs/se/requirements.json names evidence that exists. Nothing held the
reverse, so the register could cover 12 of 75 gates and every other check could
go on existing with no answer to "what does this protect?". Removing a gate
nobody can justify, or keeping one whose purpose is forgotten, are both made
blind decisions by that gap.

Counted here, as findings:

* every gate registered in scripts/verify.py that no requirement cites as
  `gate:<name>` evidence;
* every browser journey file (tests/smoke/test_*.py, tests/journeys/test_*.py)
  that no requirement cites. These are the demonstrations of what a persona can
  do, so each should answer to a requirement. Unit tests are not counted: there
  are far too many to map one by one, and the register grows by requirement.

The findings that predate this check are named in docs/se/grandfathered/reverse-trace.txt;
only those exact findings are tolerated, so a new uncited gate or journey fails the
build even when an old one has since been cited. Citing an old one from a requirement
and deleting its line is how the list shrinks.

    python scripts/check_reverse_trace.py
    python scripts/check_reverse_trace.py --count
    python scripts/check_reverse_trace.py --root /path/to/tree

Proven-against: a gate added to scripts/verify.py that no requirement cites, and
a tests/smoke/test_*.py file that no requirement cites -- red at 2 naming each;
green at 0 once a requirement cites both.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_register  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = "docs/se/requirements.json"
BROWSER_DIRS = ("tests/smoke", "tests/journeys")


def cited(root: str) -> set[str]:
    data, _ = se_register.load_json(root, REGISTER)
    items = data.get("requirements") if isinstance(data, dict) else None
    out: set[str] = set()
    for item in items if isinstance(items, list) else []:
        verification = item.get("verification") if isinstance(item, dict) else None
        evidence = verification.get("evidence") if isinstance(verification, dict) else None
        out.update(e for e in evidence or [] if isinstance(e, str))
    return out


def browser_files(root: str) -> list[str]:
    found = []
    for folder in BROWSER_DIRS:
        base = os.path.join(root, *folder.split("/"))
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if name.startswith("test_") and name.endswith(".py"):
                found.append("%s/%s" % (folder, name))
    return found


def scan(root: str) -> list[str]:
    evidence = cited(root)
    problems = []
    for gate in sorted(se_register.registered_gates(root)):
        if "gate:" + gate not in evidence:
            problems.append("scripts/verify.py: [reverse-trace-gate] gate %r protects no "
                            "requirement -- cite it from the requirement it enforces" % gate)
    for path in browser_files(root):
        if path not in evidence:
            problems.append("%s: [reverse-trace-journey] demonstrates no requirement -- cite it "
                            "from the requirement it demonstrates" % path)
    return se_register.drop_grandfathered(root, "reverse-trace", problems)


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
                "Write or extend a requirement in docs/se/requirements.json and cite the\n"
                "check as its verification evidence. Do not cite a check from a requirement\n"
                "it does not serve to lower this number."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
