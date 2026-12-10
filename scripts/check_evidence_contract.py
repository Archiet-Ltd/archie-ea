#!/usr/bin/env python
"""No unevidenced claim ships, and no gate is trusted until it has failed.

Written 30 Aug 2026 after a session in which the model running this repository
announced three conclusions it had not measured -- that the audit harness was
broken (it had just measured 1,700 page loads), that the Health Scorecard was
hanging with a scalability defect (0.04s), and that the product lacked personas
it has. Each was corrected within minutes and none reached production, because
the artifacts were measured even when the narration was not. That asymmetry is
the whole point of this file: make the MEASUREMENT the deliverable, so an
assertion without one cannot be committed by anyone -- human or model.

Two rules, both mechanical, both binding on any agent.

RULE 1 -- evidence for a behavioural change.
A commit that changes behaviour under app/ must carry either a test change in
the same commit, or an `Evidence:` trailer naming the command that was run and
what it returned. "I checked it" is not evidence; a command and its output is.

    Evidence: pytest tests/journeys/test_journey_cto.py -q -> 4 passed
    Evidence: curl -s -o /dev/null -w '%{http_code}' .../dashboard/health -> 200 in 0.45s

Docs, comments, templates-only styling and test-only commits are exempt: they
change no behaviour to measure.

RULE 1b -- a requirement for a behavioural change.
The same commits must also say which requirement they serve, so the forward
trace in docs/se/requirements.json reaches the commit that changed the code:

    Requirement: ENT-REQ-001
    Requirement: none dependency bump with no stated need

Every id must be in docs/se/requirements.json. `none` needs a reason. Forward
only (HEAD, or --range): history without the trailer is not rewritten.

RULE 2 -- provenance for a gate.
TESTING_STANDARD.md rule 7 already requires that every gate be proven against
known-bad input -- "reintroduce the defect, watch the gate go red, restore,
watch it go green. A checker nobody has seen fail is just a number." Nothing
enforced it, which is exactly the hole a model can walk through: write a
checker that has never once gone red, register it at 0, and report coverage.

So every checker registered in verify.py must carry a `Proven-against:` line in
its module docstring, naming the concrete input it was observed to fail on.

This is a ratchet, not a wall: the existing checkers predate the rule and are
counted as debt, so the number can only go down. Every NEW gate must carry its
proof on the day it lands.

    python scripts/check_evidence_contract.py                 # HEAD
    python scripts/check_evidence_contract.py --staged        # pre-commit
    python scripts/check_evidence_contract.py --range A..B    # a range
    python scripts/check_evidence_contract.py --count         # trailing = count

Proven-against: a commit touching app/ with neither a test nor an Evidence:
trailer, and a checker registered in verify.py whose docstring carries no
Proven-against line -- both observed red, then green once supplied.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EVIDENCE = re.compile(r"^\s*Evidence:\s*\S", re.M)
REQUIREMENT = re.compile(r"^\s*Requirement:\s*(\S.*)$", re.M)
PROVEN = re.compile(r"^\s*Proven-against:\s*\S", re.M)

# Changing one of these changes what the product DOES, so it needs a measurement.
BEHAVIOURAL = (".py", ".js", ".html", ".jinja", ".jinja2")

# These change nothing a user can observe, so requiring a measurement would be
# noise -- and a noisy gate gets ignored (TESTING_STANDARD.md, rule 8).
EXEMPT_PREFIXES = ("docs/", "tests/", "scripts/", "migrations/", ".github/")
EXEMPT_SUFFIXES = (".md", ".txt", ".json", ".css", ".cfg", ".toml", ".ini")


def _git(*args: str) -> str:
    proc = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True)
    return proc.stdout if proc.returncode == 0 else ""


class RangeError(Exception):
    """An explicit range git could not resolve; judging nothing would read as a pass."""


def _range_commits(rev_range: str) -> list[str]:
    proc = subprocess.run(["git", "-C", ROOT, "rev-list", *rev_range.split()],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RangeError("range %r did not resolve: %s" % (rev_range, proc.stderr.strip()))
    return proc.stdout.split()


def _behavioural(paths: list[str]) -> list[str]:
    out = []
    for path in paths:
        p = path.replace("\\", "/").strip()
        if not p or p.startswith(EXEMPT_PREFIXES) or p.endswith(EXEMPT_SUFFIXES):
            continue
        if p.startswith("app/") and p.endswith(BEHAVIOURAL):
            out.append(p)
    return out


def check_evidence(staged: bool, rev_range: str | None) -> list[str]:
    problems = []
    if staged:
        files = _git("diff", "--cached", "--name-only").splitlines()
        message = ""  # no message yet at pre-commit time; a test change must carry it
        touched_tests = any(f.startswith("tests/") for f in files)
        if _behavioural(files) and not touched_tests:
            problems.append(
                "staged change: [evidence] %d behavioural file(s) under app/ with no "
                "test change staged -- stage the test, or put an 'Evidence: <command> "
                "-> <result>' trailer in the commit message"
                % len(_behavioural(files))
            )
        return problems

    if rev_range:
        try:
            commits = _range_commits(rev_range)
        except RangeError as exc:
            return [str(exc)]
    else:
        commits = _git("rev-list", "-1", "HEAD").split()
    for sha in commits:
        files = _git("show", "--pretty=", "--name-only", sha).splitlines()
        behavioural = _behavioural(files)
        if not behavioural:
            continue
        if any(f.startswith("tests/") for f in files):
            continue
        message = _git("show", "-s", "--format=%B", sha)
        if EVIDENCE.search(message):
            continue
        problems.append(
            "%s: [evidence] changes %d behavioural file(s) under app/ with no test "
            "change and no 'Evidence:' trailer (e.g. %s)"
            % (sha[:8], len(behavioural), behavioural[0])
        )
    return problems


def requirement_problem(message: str, known_ids: set[str]) -> str | None:
    """Why this commit message traces to no requirement, or None when it does.

    Accepts `Requirement: ENT-REQ-nnn[, ENT-REQ-nnn]` where every id is in the
    register, or `Requirement: none <reason>` -- a deliberate, reasoned statement
    that no requirement is served (maintenance, a defect with no stated need).
    """
    lines = [m.group(1).strip() for m in REQUIREMENT.finditer(message)]
    if not lines:
        return "no 'Requirement:' trailer"
    for value in lines:
        none = re.match(r"^none(?:\s+(.*))?$", value, re.I | re.S)
        if none:
            if len((none.group(1) or "").strip()) >= 8:
                continue
            return "'Requirement: none' needs a reason of a few words"
        ids = [part.strip() for part in value.split(",")]
        unknown = [i for i in ids if i not in known_ids]
        if unknown:
            return ("Requirement trailer names %s, which is not in docs/se/requirements.json"
                    % ", ".join(unknown))
    return None


def _requirement_ids() -> set[str]:
    try:
        with open(os.path.join(ROOT, "docs", "se", "requirements.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return set()
    return {r.get("id") for r in data.get("requirements", []) if isinstance(r, dict)}


def _requirement_commits(rev_range: str | None) -> list[str]:
    """The commits the requirement rule judges.

    An explicit range wins, then REQUIREMENT_RANGE (set by CI to a pull
    request's own commits: its head, less its base branch and less main, so a
    stacked pull request is judged on neither). Otherwise it is everything on
    this checkout not yet on
    origin/main; on main itself, or with no remote, it is HEAD alone. A merge
    commit is judged only for what its author resolved by hand (see
    _changed_files); a file git merged automatically is not theirs to answer for,
    and the commits a merge brings in are judged as themselves. Parents of a
    merge are never guessed at.
    """
    rev_range = rev_range or os.environ.get("REQUIREMENT_RANGE") or None
    if rev_range:
        return _range_commits(rev_range)
    ahead = _git("rev-list", "origin/main..HEAD").split()
    if ahead:
        return ahead
    head = _git("rev-list", "--parents", "-n", "1", "HEAD").split()
    return head[:1] if len(head) == 2 else []


def _changed_files(sha: str) -> list[str]:
    """Files the author of this commit changed; for a merge, only hand-resolved ones."""
    if len(_git("rev-list", "--parents", "-n", "1", sha).split()) > 2:
        return _git("show", "--remerge-diff", "--pretty=", "--name-only", sha).splitlines()
    return _git("show", "--pretty=", "--name-only", sha).splitlines()


def check_requirement(rev_range: str | None) -> list[str]:
    """Every commit that changes behaviour under app/ says which requirement it serves.

    Forward only: only the commits of the change under review are judged, so
    history without the trailer is not rewritten. Not checked at pre-commit
    time, when there is no message yet.
    """
    problems = []
    known = _requirement_ids()
    try:
        commits = _requirement_commits(rev_range)
    except RangeError as exc:
        return [str(exc)]
    for sha in commits:
        files = _changed_files(sha)
        behavioural = _behavioural(files)
        if not behavioural:
            continue
        why = requirement_problem(_git("show", "-s", "--format=%B", sha), known)
        if why:
            problems.append(
                "%s: [requirement] changes %d behavioural file(s) under app/ (e.g. %s) -- %s; "
                "add 'Requirement: ENT-REQ-nnn' or 'Requirement: none <reason>'"
                % (sha[:8], len(behavioural), behavioural[0], why)
            )
    return problems


def check_provenance() -> list[str]:
    problems = []
    verify = os.path.join(ROOT, "scripts", "verify.py")
    try:
        with open(verify, encoding="utf-8") as fh:
            source = fh.read()
    except OSError:
        return ["scripts/verify.py: [provenance] unreadable"]

    referenced = sorted(set(re.findall(r'"(scripts/check_[a-z0-9_]+\.py)"', source)))
    for relpath in referenced:
        path = os.path.join(ROOT, *relpath.split("/"))
        if not os.path.exists(path):
            problems.append(
                "%s: [provenance] registered in verify.py but not on disk -- the gate "
                "enforces nothing and a fresh clone cannot run it" % relpath
            )
            continue
        with open(path, encoding="utf-8") as fh:
            head = fh.read(6000)
        if not PROVEN.search(head):
            problems.append(
                "%s: [provenance] no 'Proven-against:' line -- a checker nobody has "
                "watched fail is just a number (TESTING_STANDARD.md rule 7)" % relpath
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", action="store_true")
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--range", dest="rev_range", default=None)
    parser.add_argument("--rule", choices=["evidence", "requirement", "provenance"], action="append")

    args = parser.parse_args()

    rules = args.rule or ["evidence", "requirement", "provenance"]
    problems = []
    if "evidence" in rules:
        problems += check_evidence(args.staged, args.rev_range)
    if "requirement" in rules and not args.staged:
        problems += check_requirement(args.rev_range)
    if "provenance" in rules:
        problems += check_provenance()

    if not args.count:
        for line in problems:
            print("  " + line)
        if problems:
            print()
            print(
                "A claim is not a measurement. Supply the test, the Evidence: trailer,\n"
                "or the Proven-against: line -- see docs/DELIVERY_CONTRACT.md."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
