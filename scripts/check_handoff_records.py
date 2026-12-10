#!/usr/bin/env python
"""A handoff record nobody validates is a convention, not a control.

CLAUDE.md says "No agent proceeds past a handoff whose `approval_status` is not
`approved`", and docs/handoffs/handoff-schema.json says "non-empty
unmet_conditions implies approval_status must not be approved". Until this
checker nothing read either sentence: no script or workflow opened
docs/handoffs/. Measured when it was written, three real records were
`approved` while still listing unmet conditions -- one of them approved with
"playwright_smoke_journey_not_added" outstanding, the exact gap the
"Done means DEMONSTRATED" rule exists to stop.

Rules, per record (docs/handoffs/*.json; handoff-schema.json and the
`example-*` illustrations are skipped):

1. valid shape: an object with from, to, artifact, approval_status,
   gate_conditions, timestamp; approval_status in pending/approved/rejected;
   gate_conditions and unmet_conditions are lists of strings; timestamp parses.
2. approved means every gate condition is met: `unmet_conditions` is empty.
3. approved means something was actually checked: `gate_conditions` is not empty.
4. the file name states what the record says: <bucket>-<from>[-NN]-to-<to>.json.
5. no skipping a checkpoint: where a record hands work FROM role X, and the same
   bucket holds records handing work TO X, at least one of those must be
   approved no later than the record itself -- X cannot have started from an
   unapproved handoff, or from one approved afterwards.

The three records that already break rule 2 are history; rewriting an approval
after the fact would falsify the record, so those exact files are named in
GRANDFATHERED and everything else must be clean.

    python scripts/check_handoff_records.py
    python scripts/check_handoff_records.py --count
    python scripts/check_handoff_records.py --root /path/to/tree

Proven-against: a scratch handoff record with approval_status "approved" and a
non-empty unmet_conditions, plus a downstream record whose upstream handoff was
still "pending" -- red at 2 naming each; green at 0 once the first was marked
pending and the upstream approved.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANDOFF_DIR = os.path.join("docs", "handoffs")
STATUSES = ("pending", "approved", "rejected")
REQUIRED = ("from", "to", "artifact", "approval_status", "gate_conditions", "timestamp")


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def _parse_timestamp(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _when(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


# Historical records approved with unmet conditions. Rewriting an approval after
# the fact would falsify it, so these exact (file, rule) pairs are named; any
# other finding, including a new one of the same kind, fails.
GRANDFATHERED = {
    ("docs/handoffs/sap-s4-interface-register-builder-04-to-refuter.json", "handoff-approved-with-unmet"),
    ("docs/handoffs/sap-s4-interface-register-builder-05-to-refuter.json", "handoff-approved-with-unmet"),
    ("docs/handoffs/session-invalidation-on-logout-builder-to-refuter.json", "handoff-approved-with-unmet"),
}


def _bucket(stem: str, role_from: str, role_to: str) -> str | None:
    """The bucket slug, or None when the file name does not say from/to."""
    pattern = r"^(?P<slug>.+)-%s(?:-\d+)?-to-%s$" % (re.escape(role_from), re.escape(role_to))
    match = re.match(pattern, stem)
    return match.group("slug") if match else None


def scan(root: str) -> list[str]:
    folder = os.path.join(root, HANDOFF_DIR)
    if not os.path.isdir(folder):
        return []
    problems: list[str] = []
    records: list[tuple[str, str, dict]] = []  # (file, bucket, record)

    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json") or name == "handoff-schema.json" or name.startswith("example-"):
            continue
        rel = "%s/%s" % (HANDOFF_DIR.replace(os.sep, "/"), name)
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                record = json.load(fh)
        except (OSError, ValueError) as exc:
            problems.append("%s: [handoff-shape] not readable JSON (%s)" % (rel, exc))
            continue
        if not isinstance(record, dict):
            problems.append("%s: [handoff-shape] a record is one JSON object, not %s"
                            % (rel, type(record).__name__))
            continue

        missing = [k for k in REQUIRED if k not in record]
        if missing:
            problems.append("%s: [handoff-shape] missing %s" % (rel, ", ".join(missing)))
            continue
        shape = []
        for key in ("from", "to", "artifact"):
            if not isinstance(record[key], str) or not record[key].strip():
                shape.append("%s must be a non-empty string" % key)
        if record["approval_status"] not in STATUSES:
            shape.append("approval_status %r is not one of %s" % (record["approval_status"], "/".join(STATUSES)))
        if not _is_str_list(record["gate_conditions"]):
            shape.append("gate_conditions must be a list of strings")
        if "unmet_conditions" in record and not _is_str_list(record["unmet_conditions"]):
            shape.append("unmet_conditions must be a list of strings")
        if not _parse_timestamp(record["timestamp"]):
            shape.append("timestamp %r is not an ISO-8601 date-time" % (record["timestamp"],))
        if shape:
            problems.append("%s: [handoff-shape] %s" % (rel, "; ".join(shape)))
            continue

        if record["approval_status"] == "approved":
            if record.get("unmet_conditions") and (rel, "handoff-approved-with-unmet") not in GRANDFATHERED:
                problems.append(
                    "%s: [handoff-approved-with-unmet] approved while %d condition(s) are unmet "
                    "(first: %s) -- mark it pending until they are met"
                    % (rel, len(record["unmet_conditions"]), record["unmet_conditions"][0][:80])
                )
            if not record["gate_conditions"]:
                problems.append(
                    "%s: [handoff-approved-unchecked] approved with no gate_conditions -- "
                    "nothing was checked" % rel
                )

        bucket = _bucket(name[: -len(".json")], record["from"], record["to"])
        if bucket is None:
            problems.append(
                "%s: [handoff-filename] should be <bucket>-%s[-NN]-to-%s.json so the file "
                "says what the record says" % (rel, record["from"], record["to"])
            )
            continue
        records.append((rel, bucket, record))

    for rel, bucket, record in records:
        upstream = [r for _, b, r in records if b == bucket and r["to"] == record["from"]]
        if not upstream:
            continue
        started = _when(record["timestamp"])
        approved_before = [r for r in upstream
                           if r["approval_status"] == "approved" and _when(r["timestamp"]) <= started]
        if not approved_before:
            problems.append(
                "%s: [handoff-skipped-checkpoint] %s started work before any handoff to it was "
                "approved (upstream: %s)"
                % (rel, record["from"], ", ".join(sorted({r["approval_status"] for r in upstream})))
            )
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
                "Mark the record pending until its unmet conditions are met, or\n"
                "fix the shape/file name. Do not edit an already-pushed approval\n"
                "to hide it -- the ratchet in verification_baseline.json holds\n"
                "history; new records must be clean."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
