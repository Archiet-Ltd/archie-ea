#!/usr/bin/env python
"""A delivery risk that is not written down, owned and answered is a surprise waiting.

docs/se/risks.json is the delivery risk register: what could stop Entelim being
built, verified or deployed as intended, who owns each risk, and what answers it.
This reads it the way check_requirements_trace.py reads the requirements.

Counted here, as findings (the gate is zero -- a register that is wrong is wrong):

* the register missing or not valid JSON;
* a risk with no RISK-nnn id, no description, no likelihood or impact
  (low/medium/high), or an owner that is not a persona in ARCHETYPES;
* a status other than open / mitigated / accepted / closed;
* an `open` risk with high impact and no mitigation;
* a `mitigated` or `closed` risk whose mitigation evidence is missing, or cites a
  file that does not exist or a gate not registered in scripts/verify.py;
* an `accepted` risk with no written reason;
* `threatens` naming a requirement id that is not in docs/se/requirements.json.

    python scripts/check_risks_trace.py
    python scripts/check_risks_trace.py --count
    python scripts/check_risks_trace.py --root /path/to/tree

Proven-against: a register with an open high-impact risk and no mitigation, a
closed risk citing a gate that is not registered, an owner that is not a persona,
and a threatens id that is not a requirement -- red at 4; the same register
repaired -- green at 0.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_register  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = "docs/se/risks.json"
REQUIREMENTS = "docs/se/requirements.json"
ID = re.compile(r"^RISK-\d{3,}$")
SCALE = ("low", "medium", "high")
STATUSES = ("open", "mitigated", "accepted", "closed")
_text = se_register.text


def scan(root: str) -> list[str]:
    rel = REGISTER
    data, reason = se_register.load_json(root, REGISTER)
    if reason == "missing":
        return ["%s: [risks-register] missing -- the register is the record" % rel]
    if reason:
        return ["%s: [risks-register] %s" % (rel, reason)]
    items = data.get("risks") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return ["%s: [risks-register] needs a non-empty 'risks' list" % rel]

    gates = se_register.registered_gates(root)
    known_personas = se_register.personas(root)
    reqs, _ = se_register.load_json(root, REQUIREMENTS)
    req_ids = {r.get("id") for r in (reqs or {}).get("requirements", []) if isinstance(r, dict)}
    problems: list[str] = []
    seen: set[str] = set()
    if not known_personas:
        problems.append("tests/smoke/conftest.py: [risks-owner] ARCHETYPES cannot be read, so no "
                        "risk owner can be validated")
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            problems.append("%s: [risks-shape] entry %d is not an object" % (rel, index))
            continue
        rid = item.get("id")
        label = rid if isinstance(rid, str) else "entry %d" % index
        if not isinstance(rid, str) or not ID.match(rid):
            problems.append("%s: [risks-id] %s needs an id like RISK-001" % (rel, label))
        elif rid in seen:
            problems.append("%s: [risks-id] %s appears twice" % (rel, rid))
        else:
            seen.add(rid)
        if not _text(item.get("description")):
            problems.append("%s: [risks-description] %s has no description" % (rel, label))
        for field in ("likelihood", "impact"):
            if item.get(field) not in SCALE:
                problems.append("%s: [risks-rating] %s %s must be one of %s"
                                % (rel, label, field, "/".join(SCALE)))
        if known_personas and item.get("owner") not in known_personas:
            problems.append("%s: [risks-owner] %s owner %r is not a persona in ARCHETYPES"
                            % (rel, label, item.get("owner")))
        status = item.get("status")
        if status not in STATUSES:
            problems.append("%s: [risks-status] %s status must be one of %s"
                            % (rel, label, "/".join(STATUSES)))
            continue

        mitigation = item.get("mitigation")
        mitigation = mitigation if isinstance(mitigation, dict) else {}
        evidence = se_register.evidence_list(mitigation.get("evidence"))
        if status == "open" and item.get("impact") == "high" and not _text(mitigation.get("plan")):
            problems.append("%s: [risks-open-high] %s is open at high impact with no mitigation "
                            "plan" % (rel, label))
        if status in ("mitigated", "closed"):
            if evidence is None:
                problems.append("%s: [risks-evidence] %s is %s but names no evidence"
                                % (rel, label, status))
            else:
                for entry in evidence:
                    why = se_register.evidence_problem(root, entry, gates)
                    if why:
                        problems.append("%s: [risks-evidence] %s %s" % (rel, label, why))
        if status == "accepted" and not _text(item.get("acceptance_reason")):
            problems.append("%s: [risks-accepted] %s is accepted with no acceptance_reason"
                            % (rel, label))
        threatens = item.get("threatens", [])
        if not isinstance(threatens, list):
            problems.append("%s: [risks-threatens] %s threatens must be a list" % (rel, label))
        else:
            for rq in threatens:
                if rq not in req_ids:
                    problems.append("%s: [risks-threatens] %s threatens %r, which is not a "
                                    "requirement in %s" % (rel, label, rq, REQUIREMENTS))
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
                "Fix the entry in docs/se/risks.json. A risk is closed by evidence that\n"
                "exists, not by editing its status."
            )
    print(len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
