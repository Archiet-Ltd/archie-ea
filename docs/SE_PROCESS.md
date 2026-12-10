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
| Technical requirements definition | `docs/se/requirements.json`, one statement per requirement with a stakeholder and a measure | `requirements-trace` | the register holds 12 system-level rules; feature requirements still live in briefs |
| Logical decomposition | `derives_from` links between requirements | `requirements-trace` | not yet used |
| Design solution definition | architect roles and ADRs under `docs/adr/` | handoff approval | no design-review checklist |
| Product implementation | builder role, `scripts/verify.py` | the whole gate suite | none |
| Product integration | CI on every push | CI jobs in `.github/workflows/ci.yml` | none |
| Product verification | tests and gates, cited per requirement | `requirements-trace` (evidence exists) | it checks the evidence exists, not that it passes; passing is `verify.py` and CI |
| Product validation | Playwright persona journeys | `tests/smoke/` | none |
| Product transition | `scripts/deploy_verified.sh`, the `Production deploy` workflow | the script's own proofs | none |
| Technical planning | task brief and handoffs | `handoff-records` | no schedule or resource plan |
| Requirements management | `docs/se/requirements.json` under version control | `requirements-trace` | no change-impact check when a requirement moves |
| Interface management | contract subset for `/api/v1` | `interface-contract-*` gates | no register for non-API interfaces |
| Technical risk management | the platform risk register models customer risk | none for Entelim's own delivery | missing |
| Configuration management | git, committed baselines, `/version` build id | `deploy_verified.sh` | none |
| Technical data management | `docs/`, `docs/se/` | `docs-drift`, `public-repo-hygiene` | none |
| Technical assessment | the refuter and QA roles; browser walkthrough | `handoff-records` for the approval step | no formal review events |
| Technical decision analysis | ADRs | none | ADRs have no required options-considered section |

### Reviews

NASA's SRR, PDR, CDR and TRR are not run as events. Their purpose is carried by
the handoffs: brief approved (business analyst to solution architect) stands in
for the requirements review, tech lead to builder for the design review, and
builder to refuter for the readiness review. `handoff-records` enforces that
each handoff is well-formed, is not approved with an unmet gate condition, and
is not acted on while the handoff into the next role is unapproved.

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
| `requirements-trace` | zero | every requirement has a measure and evidence that exists |
| `handoff-records` | ratchet | handoff records follow `handoff-schema.json` and the approval rule |

Both run in `python scripts/verify.py` and `--tag static`. Both are proven
against a known-bad input in `tests/test_gates_actually_fail.py`.

## Known gaps

- Requirements trace forward only. Nothing yet fails a gate or test that
  protects no requirement, and a commit does not name the requirement it serves.
- The register holds 12 platform-level rules, not the product's functional
  requirements.
- Three historical handoff records are approved with unmet conditions. They are
  counted by the ratchet and left as written.
- No risk register for Entelim's own delivery, no concept of operations, no
  formal review events.
