#!/usr/bin/env python
"""A review where the author approves their own work is a signature, not a review.

The delivery pipeline hands work role to role (docs/handoffs/*.json), and
scripts/check_handoff_records.py makes sure a handoff is well formed. Neither
says that anyone other than the author LOOKED at the work. A review event is the
record that someone did: docs/se/reviews/<handoff-file-stem>.json.

Three handoffs are formal review points (NPR 7123.1 requirements, design and
readiness reviews):

    business-analyst  -> solution-architect   requirements review
    tech-lead         -> builder              design review
    builder           -> refuter              readiness review

A review record names the handoff it closes, its kind, the author_role (who
produced the work, which must be the handoff's `from`), a reviewer_role that is
a role listed in docs/se/roles.json, a decision (approved / changes_requested /
rejected), non-empty findings (what was checked and what was found) and a
timestamp.

Counted here, as findings:

* a review record with a bad shape, naming a handoff that does not exist, whose
  kind does not match that handoff's transition, whose author_role is not the
  handoff's `from`, or whose reviewer_role is unknown;
* a reviewer who is also the author -- the one rule that makes a review a review;
* an approved handoff on a review transition whose review is missing, or whose
  decision is not approved.

This is a RATCHET. Handoffs approved before review events existed are history:
writing reviews for them now would fabricate events that did not happen, so
their findings are named in docs/se/grandfathered/review-events.txt and only
those exact findings are tolerated. A review that fails its own checks does not
count as a review. A new approved handoff on a review transition must carry a
real review.

    python scripts/check_review_events.py
    python scripts/check_review_events.py --count
    python scripts/check_review_events.py --root /path/to/tree

Proven-against: an approved tech-lead -> builder handoff with no review record,
and a review record whose reviewer_role equals its author_role -- red at 2
naming each; green at 0 once a review by a different role exists.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_register  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANDOFFS = "docs/handoffs"
REVIEWS = "docs/se/reviews"
ROLES = "docs/se/roles.json"
KINDS = {
    ("business-analyst", "solution-architect"): "requirements",
    ("tech-lead", "builder"): "design",
    ("builder", "refuter"): "readiness",
}
DECISIONS = ("approved", "changes_requested", "rejected")
REQUIRED = ("handoff", "kind", "author_role", "reviewer_role", "decision", "findings", "timestamp")


def _json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _timestamp_ok(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def roles(root: str):
    """The roles a review may come from, or None when the registry cannot be read."""
    record = _json(os.path.join(root, *ROLES.split("/")))
    if not isinstance(record, dict) or not isinstance(record.get("roles"), list):
        return None
    return {r for r in record["roles"] if isinstance(r, str)}


def handoffs(root: str) -> dict[str, dict]:
    """Approved-or-not handoff records keyed by repo-relative path."""
    folder = os.path.join(root, *HANDOFFS.split("/"))
    out: dict[str, dict] = {}
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json") or name == "handoff-schema.json" or name.startswith("example-"):
            continue
        record = _json(os.path.join(folder, name))
        if isinstance(record, dict):
            out["%s/%s" % (HANDOFFS, name)] = record
    return out


def scan(root: str) -> list[str]:
    known_roles = roles(root)
    all_handoffs = handoffs(root)
    problems: list[str] = []
    if known_roles is None:
        problems.append("%s: [review-roles] the role registry is missing or unreadable, so no "
                        "reviewer can be validated" % ROLES)
        known_roles = set()
    reviews: dict[str, dict] = {}  # handoff path -> review record
    duplicated: set[str] = set()

    folder = os.path.join(root, *REVIEWS.split("/"))
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    for name in names:
        if not name.endswith(".json"):
            continue
        rel = "%s/%s" % (REVIEWS, name)
        record = _json(os.path.join(folder, name))
        if not isinstance(record, dict):
            problems.append("%s: [review-shape] not a readable JSON object" % rel)
            continue
        missing = [k for k in REQUIRED if k not in record]
        if missing:
            problems.append("%s: [review-shape] missing %s" % (rel, ", ".join(missing)))
            continue
        bad = [k for k in ("handoff", "kind", "author_role", "reviewer_role")
               if not isinstance(record[k], str) or not record[k].strip()]
        if record["decision"] not in DECISIONS:
            bad.append("decision must be one of %s" % "/".join(DECISIONS))
        findings = record["findings"]
        if not (isinstance(findings, list) and findings
                and all(isinstance(f, str) and f.strip() for f in findings)):
            bad.append("findings must list what was checked and found")
        if not _timestamp_ok(record["timestamp"]):
            bad.append("timestamp is not ISO-8601")
        if bad:
            problems.append("%s: [review-shape] %s" % (rel, "; ".join(bad)))
            continue

        handoff = all_handoffs.get(record["handoff"])
        if handoff is None:
            problems.append("%s: [review-handoff] names %s, which is not a handoff record"
                            % (rel, record["handoff"]))
            continue
        valid = True
        expected = KINDS.get((handoff.get("from"), handoff.get("to")))
        if expected is None:
            problems.append("%s: [review-kind] %s is not a review transition (%s -> %s)"
                            % (rel, record["handoff"], handoff.get("from"), handoff.get("to")))
            continue
        if record["kind"] != expected:
            valid = False
            problems.append("%s: [review-kind] this transition is a %s review, not %s"
                            % (rel, expected, record["kind"]))
        if record["author_role"] != handoff.get("from"):
            valid = False
            problems.append("%s: [review-author] author_role %r is not the handoff's from (%r)"
                            % (rel, record["author_role"], handoff.get("from")))
        if record["reviewer_role"] == record["author_role"]:
            valid = False
            problems.append("%s: [review-independence] %s reviewed its own work -- a review "
                            "needs a different role" % (rel, record["reviewer_role"]))
        if known_roles is not None and record["reviewer_role"] not in known_roles:
            valid = False
            problems.append("%s: [review-reviewer] %r is not a role in %s"
                            % (rel, record["reviewer_role"], ROLES))
        if record["handoff"] in reviews or record["handoff"] in duplicated:
            duplicated.add(record["handoff"])
            reviews.pop(record["handoff"], None)
            problems.append("%s: [review-duplicate] more than one review record names %s -- keep "
                            "one record per handoff" % (rel, record["handoff"]))
            valid = False
        if valid:
            reviews[record["handoff"]] = record

    for path, handoff in all_handoffs.items():
        if (handoff.get("from"), handoff.get("to")) not in KINDS:
            continue
        if handoff.get("approval_status") != "approved":
            continue
        review = reviews.get(path)
        if review is None:
            problems.append("%s: [review-missing] approved %s -> %s handoff has no valid review event "
                            "in %s" % (path, handoff["from"], handoff["to"], REVIEWS))
        elif review["decision"] != "approved":
            problems.append("%s: [review-not-approved] approved handoff, but its review decided "
                            "%s" % (path, review["decision"]))
    return se_register.drop_grandfathered(root, "review-events", problems)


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
                "Add docs/se/reviews/<handoff-file-stem>.json written by a role other than\n"
                "the author, after the review actually happened. Do not backfill reviews\n"
                "for historical handoffs -- the ratchet in verification_baseline.json\n"
                "holds history."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
