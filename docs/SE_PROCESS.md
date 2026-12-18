# Systems engineering process and modelling plan

Binding on every agent that works this repository, human or model, alongside
[`DELIVERY_CONTRACT.md`](DELIVERY_CONTRACT.md). It tailors the NASA systems
engineering processes (NPR 7123.1) and the model-based approach in
NASA-HDBK-1009A to Entelim's own delivery.

## Status of the standards

NASA-HDBK-1009A is an endorsed handbook and is not a NASA mandatory standard;
the NASA Systems Engineering Handbook is guidance, and NPR 7123.1 holds the
requirements. Nothing outside this repository obliges Entelim to follow them.
They are adopted here by decision, **tailored**, and only where a check enforces
the adoption. A step with no enforcement is listed as a gap below, never as
followed.

SysML is not used. HDBK-1009A states its method is tool-agnostic and that "any
modeling language can be applied to the metamodel"; what it requires is the
metamodel and a written modelling plan, both given below. Entelim's backbone is
ArchiMate 3.2 (see `DESIGN.md`), and a second authoritative model in another
language would break ADR 0008 (one system of record per concept).

## Process map

| NPR 7123.1 process | How Entelim carries it | Enforced by | Gap |
|---|---|---|---|
| Stakeholder expectation definition | the eleven personas in `tests/smoke/conftest.py`; the brief's context and objective | persona walkthrough and authorisation tests | no concept of operations or measures of effectiveness per persona |
| Technical requirements definition | `docs/se/requirements.json`, one statement per requirement with a stakeholder persona and a measure | `requirements-trace` | the register holds 14 system-level rules; feature requirements still live in briefs |
| Logical decomposition | `derives_from` links between requirements | `requirements-trace` | not yet used |
| Design solution definition | architect roles and ADRs under `docs/adr/` | handoff approval | no design-review checklist |
| Product implementation | builder role, `scripts/verify.py` | the whole gate suite | none |
| Product integration | CI on every push | CI jobs in `.github/workflows/ci.yml` | none |
| Product verification | tests and gates, cited per requirement | `requirements-trace` (evidence exists) | it checks the evidence exists, not that it passes; passing is `verify.py` and CI |
| Product validation | Playwright persona journeys | `tests/smoke/` | none |
| Product transition | `scripts/deploy_verified.sh`, the `Production deploy` workflow | the script's own proofs | none |
| Technical planning | task brief and handoffs | `handoff-records` | no schedule or resource plan |
| Requirements management | `docs/se/requirements.json` under version control; a `Requirement:` trailer on behavioural commits | `requirements-trace`, `reverse-trace`, `evidence-contract` | no change-impact check when a requirement moves |
| Interface management | contract subset for `/api/v1` | `interface-contract-*` gates | no register for non-API interfaces |
| Technical risk management | `docs/se/risks.json`, owned by personas | `risks-trace` | the register is seeded with seven delivery risks, not a full analysis |
| Configuration management | git, committed baselines, `/version` build id | `deploy_verified.sh` | none |
| Technical data management | `docs/`, `docs/se/` | `docs-drift`, `public-repo-hygiene` | none |
| Technical assessment | the refuter and QA roles; browser walkthrough | `review-events`, `handoff-records` | review depth is a reviewer's findings, not a checklist |
| Technical decision analysis | ADRs | none | ADRs have no required options-considered section |

### Reviews

NASA's SRR, PDR, CDR and TRR are not run as ceremonies. Their purpose is carried
by three handoffs, each of which needs a review event:

| Handoff | Review | Record |
|---|---|---|
| business analyst to solution architect | requirements | `docs/se/reviews/<handoff-file-stem>.json` |
| tech lead to builder | design | same |
| builder to refuter | readiness | same |

A review record names the handoff it closes, its kind, the author role, a
reviewer role listed in `docs/se/roles.json`, a decision, and findings stating what was
checked and found. `review-events` fails a reviewer who is the author, a record
that does not match its handoff, and an approved handoff with no approved
review. The 12 handoffs approved before review events existed are counted and
left as they are; no review is written for a review that did not happen.
`handoff-records` separately enforces that each handoff is well-formed, is not
approved with an unmet gate condition, and is not acted on while the handoff
into the next role is unapproved.

## Metamodel and modelling plan

HDBK-1009A section 7 relates stakeholders, needs, objectives, requirements,
measures, verification and validation, and the structure and behaviour that
satisfy them. Entelim expresses each in its own stores:

| Metamodel element | Entelim representation |
|---|---|
| Stakeholder | `Stakeholder` (motivation layer); the eleven personas |
| Need, objective | Driver and Goal elements |
| Measure of effectiveness | Metric element; the `measure` field of a requirement |
| Requirement | `Requirement` with its `archimate_element_id`; for Entelim itself, `docs/se/requirements.json` |
| Constraint | `ConstraintElement` |
| Verification and validation case | `TestCase` (`requirement_id`); archetype journeys; `verify.py` gates |
| V&V result | CI runs and `verify.py` output |
| Structure, behaviour | ArchiMate application, business and technology elements |
| Traceability | `RequirementsTraceabilityMatrix` for customers; the register's `verification.evidence` for Entelim |

Why Entelim's own requirements are in a JSON file and not in a tenant: CI has to
check them without a database, and they must change in the same commit as the
code they constrain. This is a different concept from a customer's requirement
data, not a second store of it.

Conventions for the register:

- id `ENT-REQ-nnn`, never reused; retire a requirement by editing its statement,
  not by deleting its id.
- the statement contains "shall" and names one behaviour.
- the measure is the number or condition that decides it, stated so a query,
  test or gate could produce it.
- verification method is one of test, analysis, inspection, demonstration; a
  `test` cites a file under `tests/`.
- evidence is a repo path that exists or `gate:<name>` for a registered gate.

## Enforcement

| Check | Kind | What it holds |
|---|---|---|
| `requirements-trace` | zero | every requirement has a stakeholder persona, a measure and evidence that exists |
| `reverse-trace` | ratchet | every gate and browser journey is cited by a requirement; the count of those that are not can only fall |
| `risks-trace` | zero | every delivery risk is rated, owned by a persona and answered |
| `review-events` | ratchet | approved requirements, design and readiness handoffs carry an independent review |
| `verdicts-trace` | zero | every pipeline verdict names a real requirement and records its frozen test failing with the change off and passing with it on |
| `handoff-records` | ratchet | handoff records follow `handoff-schema.json` and the approval rule |
| `evidence-contract` (requirement rule) | ratchet | a commit that changes behaviour under `app/` carries `Requirement: ENT-REQ-nnn` or `Requirement: none <reason>` |

All run in `python scripts/verify.py`, and all but the commit rule run in
`--tag static`. Each is proven against a known-bad input in
`tests/test_gates_actually_fail.py`, and the trailer parser in
`tests/test_requirement_trailer.py`.

### Risk register

`docs/se/risks.json`: id `RISK-nnn`, description, likelihood and impact
(low, medium, high), an owner who is a persona, a status (open, mitigated,
accepted, closed), a mitigation, and optionally `threatens`, the requirement ids
put at risk. A mitigated or closed risk cites evidence that exists; an open risk
at high impact states its mitigation plan; an accepted risk gives its reason.

### Autonomous delivery pipeline

The build machines run a brief-driven pipeline that writes a frozen test, has
two builders answer it, runs the test with the change switched off, and has an
independent family review the result. It joins the process above in three ways.

- **A requirement id in every brief.** A brief carries `Requirement ID:
  ENT-REQ-nnn`. The stage gate refuses a brief whose id is not in
  `docs/se/requirements.json`, and the commits it produces carry the matching
  `Requirement:` trailer.
- **A verdict per delivered brief.** After the last step succeeds the pipeline
  writes `docs/se/verdicts/<brief>.json`: the requirement, the base commit, the
  frozen test and its digest, `fix_off: fail` and `fix_on: pass`.
  `verdicts-trace` rejects any verdict that names no real requirement or does not
  record that pair. A requirement is reported verified by its verdict, not by the
  brief having been delivered.
- **Full verification before delivery.** The pipeline runs `python
  scripts/verify.py` on the delivered tree before it writes the verdict, and
  production deploys still refuse a commit whose required CI checks are not
  green, then wait for the reviewer's approval.

The pipeline never runs the review roster end to end unattended: a human go-ahead
remains the checkpoint between roles.

## Known gaps

- The reverse-trace count is the number of checks not yet tied to a requirement.
  Lowering it means writing requirements, not editing citations.
- The register holds 14 platform-level rules, not the product's functional
  requirements.
- Three historical handoff records are approved with unmet conditions, and
  twelve approved handoffs predate review events. Both are counted by ratchets
  and left as written.
- The requirement trailer is checked on HEAD and on a range, not at pre-commit
  time, because there is no message yet.
- No concept of operations, schedule or resource plan.
