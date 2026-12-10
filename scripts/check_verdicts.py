#!/usr/bin/env python
"""A requirement is verified by a verdict, not by a claim that it was delivered.

The autonomous delivery pipeline writes one file per delivered brief to
docs/se/verdicts/<brief>.json once its frozen test has been run both ways: it
failed with the change switched off and passed with the change on. This reads
those files the way check_requirements_trace.py reads the register.

Counted here, as findings (the gate is zero -- a verdict that is wrong is wrong):

* a verdict that is not valid JSON, or a docs/se/verdicts folder entry that is
  not a .json file;
* a `requirement` that is not an id in docs/se/requirements.json;
* `fix_off` not recorded as "fail", or `fix_on` not recorded as "pass" -- a test
  that passes with the change off proves nothing about the change;
* `tests_sha256` that is not a 64-character hex digest, or `base_commit` that is
  not a 40-character hex commit id;
* a `test` that is not a repo-relative path, or a missing brief name or timestamp.

    python scripts/check_verdicts.py
    python scripts/check_verdicts.py --count
    python scripts/check_verdicts.py --root /path/to/tree

Proven-against: a verdict naming a requirement that is not in the register, with
fix_off recorded as "pass" and a short base_commit -- red at 3; the same verdict
repaired -- green at 0.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_register  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = "docs/se/requirements.json"
FOLDER = "docs/se/verdicts"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")


def requirement_ids(root: str) -> set[str]:
    data, _ = se_register.load_json(root, REGISTER)
    items = data.get("requirements") if isinstance(data, dict) else None
    return {i["id"] for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)} \
        if isinstance(items, list) else set()


def _inside(root: str, entry: str) -> bool:
    """False when following symlinks puts the path outside the repository."""
    path = os.path.realpath(os.path.join(root, *re.split(r"[\\/]", entry)))
    top = os.path.realpath(root)
    return os.path.commonpath([path, top]) == top


def scan(root: str) -> list[str]:
    base = os.path.join(root, *FOLDER.split("/"))
    if not os.path.isdir(base):
        return []
    known = requirement_ids(root)
    problems = []
    for name in sorted(os.listdir(base)):
        rel = "%s/%s" % (FOLDER, name)
        if not name.endswith(".json"):
            if name != ".gitkeep":
                problems.append("%s: [verdict-file] only <brief>.json verdicts belong here" % rel)
            continue
        try:
            with open(os.path.join(base, name), encoding="utf-8") as fh:
                verdict = json.load(fh)
        except (OSError, ValueError) as exc:
            problems.append("%s: [verdict-json] not readable JSON (%s)" % (rel, exc))
            continue
        if not isinstance(verdict, dict):
            problems.append("%s: [verdict-json] must be a JSON object" % rel)
            continue
        requirement = verdict.get("requirement")
        if not isinstance(requirement, str) or requirement not in known:
            problems.append("%s: [verdict-requirement] %r is not an id in %s"
                            % (rel, verdict.get("requirement"), REGISTER))
        if verdict.get("fix_off") != "fail":
            problems.append("%s: [verdict-fix-off] the frozen test must be recorded as failing "
                            "with the change off (got %r)" % (rel, verdict.get("fix_off")))
        if verdict.get("fix_on") != "pass":
            problems.append("%s: [verdict-fix-on] the frozen test must be recorded as passing "
                            "with the change on (got %r)" % (rel, verdict.get("fix_on")))
        if not isinstance(verdict.get("tests_sha256"), str) or not SHA256.match(verdict["tests_sha256"]):
            problems.append("%s: [verdict-digest] tests_sha256 must be a 64-character hex digest" % rel)
        if not isinstance(verdict.get("base_commit"), str) or not COMMIT.match(verdict["base_commit"]):
            problems.append("%s: [verdict-commit] base_commit must be a 40-character commit id" % rel)
        test = verdict.get("test")
        if (not isinstance(test, str) or not test.strip() or test.startswith(("/", "\\"))
                or re.match(r"^[A-Za-z]:", test) or ".." in re.split(r"[\\/]", test)):
            problems.append("%s: [verdict-test] test must be a repo-relative path" % rel)
        elif not _inside(root, test):
            problems.append("%s: [verdict-test] test resolves outside the repository" % rel)
        for key in ("brief", "at"):
            if not se_register.text(verdict.get(key)):
                problems.append("%s: [verdict-field] %s is required" % (rel, key))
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
                "A verdict is written by the pipeline after it runs the frozen test with the\n"
                "change off and on. Re-run the brief rather than editing the file."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
