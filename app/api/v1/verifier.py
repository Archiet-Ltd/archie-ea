"""Verifier write-path API (ENT-V-1, ENT-V-5..8).

A single CSRF-exempt, key-authenticated blueprint. Every keyed query and write
carries an explicit organisation predicate from the key, in addition to the
tenant filter.
"""

import logging
from datetime import datetime

from flask import Blueprint, current_app, g, request

from app._bootstrap.build_info import get_build_id
from app.auth.api_key import api_key_auth, require_scope, require_verifier_org
from app.extensions import db
from app.utils.api_response import (
    error_response,
    not_found_response,
    success_response,
    validation_error_response,
)

logger = logging.getLogger(__name__)

IFIOK_ORG_ID = 68
VERIFIER_SCOPE = "verifier:write"
BUILDER_SCOPE = "builder:claim"

verifier_bp = Blueprint("verifier", __name__)


def _issue_builder(db_session, org_id, scopes=BUILDER_SCOPE, label="test-builder"):
    """Issue a builder-scoped API key with an explicit label.

    Mirrors the verifier-key helper so tests can mint a second, distinctly
    labelled builder key (K1 vs K2) and assert per-key task ownership.
    """
    from app.models.verifier_api_key import VerifierApiKey

    key, secret = VerifierApiKey.issue(
        organization_id=org_id, label=label, scopes=scopes
    )
    db_session.add(key)
    db_session.commit()
    return key, secret


def _verifier_org_id():
    """The organisation that owns verifier tasks (falls back to the key's org)."""
    return current_app.config.get("IFIOK_VERIFIER_ORG_ID", g.current_org_id)


def _requirement_verified(element):
    """A requirement is verified only while the latest verdict for the current
    served commit is Verified."""
    from app.models.verdict import Verdict

    served = get_build_id()
    latest = (
        Verdict.query.filter_by(
            requirement_element_id=element.id,
            served_commit=served,
            organization_id=g.current_org_id,
        )
        .order_by(Verdict.id.desc())
        .first()
    )
    return latest is not None and latest.status == Verdict.VERIFIED


def _requirement_json(element):
    from app.models.verdict import Verdict

    latest = (
        Verdict.query.filter_by(
            requirement_element_id=element.id,
            organization_id=g.current_org_id,
        )
        .order_by(Verdict.id.desc())
        .first()
    )
    return {
        "id": element.id,
        "name": element.name,
        "status": element.status,
        "verified": _requirement_verified(element),
        "latest_verdict": (
            {
                "status": latest.status,
                "served_commit": latest.served_commit,
                "result_line": latest.result_line,
                "unmet_parts": latest.unmet_parts,
                "recorded_by": latest.recorded_by,
            }
            if latest
            else None
        ),
        "source_kind": element.source_kind,
        "source_ref": element.source_ref,
    }


def _gap_json(element):
    """Serialize a Gap element for API responses."""
    props = element.custom_properties or {}
    return {
        "id": element.id,
        "name": element.name,
        "difference": props.get("difference"),
        "closing_condition": props.get("closing_condition"),
        "date": props.get("date"),
        "requirement_id": props.get("requirement_id"),
        "status": element.status,
        "source_kind": element.source_kind,
        "source_ref": element.source_ref,
    }


@verifier_bp.route("/requirements", methods=["POST"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def post_requirement():
    """Store a verifier-posted requirement as a Proposed Requirement."""
    from app.services.archimate_backbone import create_backbone_element

    data = request.get_json(silent=True) or {}
    sentence = (data.get("ears_sentence") or data.get("sentence") or "").strip()
    name = (data.get("name") or sentence).strip()
    if not name:
        return validation_error_response(
            {"name": "a requirement name or EARS sentence is required"}
        )

    description_parts = [sentence or data.get("description") or name]
    for label, key in (
        ("Pattern", "pattern"),
        ("Stakeholder", "stakeholder"),
        ("Screen", "screen"),
        ("Test", "test"),
        ("Source element", "source_element"),
    ):
        value = data.get(key)
        if value:
            description_parts.append(f"{label}: {value}")

    element = create_backbone_element(
        element_type="Requirement",
        layer="motivation",
        name=name[:500],
        description="\n".join(description_parts),
        organization_id=g.current_org_id,
    )
    element.status = "Proposed"
    element.source_kind = "assistant"
    element.source_ref = str(data.get("source_ref") or g.api_key.label)
    element.source_label = g.api_key.label
    db.session.commit()

    logger.info("verifier posted Proposed requirement id=%s org=%s", element.id, g.current_org_id)
    return success_response(_requirement_json(element), status_code=201)


@verifier_bp.route("/requirements", methods=["GET"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def list_requirements():
    """List Requirement elements in the key's organisation."""
    from app.models.models import ArchiMateElement

    elements = (
        ArchiMateElement.query.filter_by(
            type="Requirement", organization_id=g.current_org_id
        )
        .order_by(ArchiMateElement.id.desc())
        .limit(500)
        .all()
    )
    return success_response([_requirement_json(e) for e in elements])


@verifier_bp.route("/gaps", methods=["POST"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def post_gap():
    """Store a verifier-posted gap as a Proposed Gap element."""
    from app.models.models import ArchiMateElement
    from app.services.archimate_backbone import create_backbone_element

    data = request.get_json(silent=True)
    # H1: JSON body must be an object
    if not isinstance(data, dict):
        return error_response("Validation failed", code="VALIDATION_ERROR", details={"body": "a JSON object is required"}, status_code=422)

    # H2, H3: name, closing_condition, difference, date, source_ref must be strings (or absent/null)
    for field in ("name", "closing_condition", "difference", "date", "source_ref"):
        value = data.get(field)
        if value is not None and not isinstance(value, str):
            return error_response("Validation failed", code="VALIDATION_ERROR", details={field: "must be a string"}, status_code=422)

    name = (data.get("name") or "").strip()
    closing_condition = (data.get("closing_condition") or "").strip()

    if not name:
        return error_response("Validation failed", code="VALIDATION_ERROR", details={"name": "required"}, status_code=422)
    if not closing_condition:
        return error_response("Validation failed", code="VALIDATION_ERROR", details={"closing_condition": "required"}, status_code=422)

    # H6, H7: closing_condition and difference limited to 20000 characters (inclusive)
    if len(closing_condition) > 20000:
        return error_response("Validation failed", code="VALIDATION_ERROR", details={"closing_condition": "must be at most 20000 characters"}, status_code=422)

    difference = (data.get("difference") or "").strip()
    if len(difference) > 20000:
        return error_response("Validation failed", code="VALIDATION_ERROR", details={"difference": "must be at most 20000 characters"}, status_code=422)

    date = (data.get("date") or "").strip()

    # H4, H5: requirement_id must be an integer or string of digits (or absent/null)
    requirement_id = data.get("requirement_id")
    if requirement_id is not None:
        if isinstance(requirement_id, int):
            pass  # valid
        elif isinstance(requirement_id, str) and requirement_id.isdigit():
            requirement_id = int(requirement_id)
        else:
            return error_response("Validation failed", code="VALIDATION_ERROR", details={"requirement_id": "must be an integer or a string of digits"}, status_code=422)

    # If requirement_id provided, verify it exists in the same organisation
    if requirement_id is not None:
        req_element = ArchiMateElement.query.filter_by(
            id=requirement_id, type="Requirement", organization_id=g.current_org_id
        ).first()
        if req_element is None:
            return error_response("Validation failed", code="VALIDATION_ERROR", details={"requirement_id": "requirement not found in this organisation"}, status_code=422)

    # Build description from the gap fields
    description_parts = []
    if difference:
        description_parts.append(f"Difference: {difference}")
    if closing_condition:
        description_parts.append(f"Closing condition: {closing_condition}")
    if date:
        description_parts.append(f"Date: {date}")
    if requirement_id:
        description_parts.append(f"Linked requirement: {requirement_id}")

    element = create_backbone_element(
        element_type="Gap",
        layer="Implementation",
        name=name[:500],
        description="\n".join(description_parts) if description_parts else name,
        organization_id=g.current_org_id,
    )
    element.status = "Proposed"
    element.source_kind = "assistant"
    element.source_ref = str(data.get("source_ref") or g.api_key.label)
    element.source_label = g.api_key.label

    # Store gap-specific fields in custom_properties
    props = {
        "source_model": "Gap",
        "difference": difference,
        "closing_condition": closing_condition,
        "date": date,
    }
    if requirement_id is not None:
        props["requirement_id"] = requirement_id
    element.custom_properties = props

    db.session.commit()

    logger.info("verifier posted Proposed gap id=%s org=%s", element.id, g.current_org_id)
    return success_response(_gap_json(element), status_code=201)


@verifier_bp.route("/gaps/<int:element_id>", methods=["GET"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
def get_gap(element_id):
    """Retrieve a Gap element by ID for the key's organisation."""
    from app.models.models import ArchiMateElement

    element = ArchiMateElement.query.filter_by(
        id=element_id, type="Gap", organization_id=g.current_org_id
    ).first()
    if element is None:
        return not_found_response("Gap")

    return success_response(_gap_json(element))


@verifier_bp.route("/verdicts", methods=["POST"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def post_verdict():
    """Record the verifier's verdict (Verified|Failed) on a requirement."""
    from app.models.models import ArchiMateElement
    from app.models.verdict import Verdict

    data = request.get_json(silent=True) or {}
    req_id = data.get("requirement_element_id")
    status = (data.get("status") or "").strip().capitalize()
    if status not in (Verdict.VERIFIED, Verdict.FAILED):
        return validation_error_response(
            {"status": f"must be '{Verdict.VERIFIED}' or '{Verdict.FAILED}'"}
        )
    if not req_id:
        return validation_error_response({"requirement_element_id": "required"})

    element = ArchiMateElement.query.filter_by(
        id=req_id, type="Requirement", organization_id=g.current_org_id
    ).first()
    if element is None:
        return not_found_response("Requirement")

    verdict = Verdict(
        requirement_element_id=element.id,
        status=status,
        served_commit=get_build_id(),
        command=data.get("command"),
        result_line=data.get("result_line"),
        unmet_parts=data.get("unmet_parts"),
        recorded_by=g.api_key.label,
    )
    verdict.organization_id = g.current_org_id
    db.session.add(verdict)

    if status == Verdict.FAILED:
        from app.models.requirement_task import RequirementTask

        task = (
            RequirementTask.query.filter_by(
                requirement_element_id=element.id,
                organization_id=g.current_org_id,
            )
            .order_by(RequirementTask.id.desc())
            .first()
        )
        if task is not None:
            task.status = RequirementTask.REOPENED
            task.unmet_parts = data.get("unmet_parts")

    db.session.commit()

    logger.info(
        "verifier recorded %s verdict req=%s commit=%s", status, element.id, verdict.served_commit
    )
    return success_response(
        {
            "verdict_id": verdict.id,
            "requirement": _requirement_json(element),
        },
        status_code=201,
    )


@verifier_bp.route("/work-packages", methods=["POST"])
@api_key_auth
@require_scope(BUILDER_SCOPE)
@require_verifier_org
def claim_work_package():
    """A builder identity claims a Confirmed requirement."""
    from app.models.models import ArchiMateElement
    from app.models.requirement_task import RequirementTask

    data = request.get_json(silent=True) or {}
    req_id = data.get("requirement_element_id")
    if not req_id:
        return validation_error_response({"requirement_element_id": "required"})

    element = ArchiMateElement.query.filter_by(
        id=req_id, type="Requirement", organization_id=g.current_org_id
    ).first()
    if element is None:
        return not_found_response("Requirement")
    if element.status != "Confirmed":
        return error_response(
            f"Only a Confirmed requirement can be claimed (this one is {element.status}).",
            status_code=409,
        )

    now = datetime.utcnow()
    task = RequirementTask(
        requirement_element_id=element.id,
        holder=g.api_key.label,
        status=RequirementTask.CLAIMED,
        claimed_at=now,
    )
    # The task is owned by the key's organisation.
    task.organization_id = g.current_org_id
    db.session.add(task)
    db.session.commit()
    logger.info("builder %s claimed requirement %s (task %s)", g.api_key.label, element.id, task.id)
    return success_response(
        {
            "task_id": task.id,
            "requirement_element_id": element.id,
            "holder": task.holder,
            "status": task.status,
            "claimed_at": task.claimed_at.isoformat() + "Z",
        },
        status_code=201,
    )


@verifier_bp.route("/work-packages/<int:task_id>/deliver", methods=["POST"])
@api_key_auth
@require_scope(BUILDER_SCOPE)
@require_verifier_org
def deliver_work_package(task_id):
    """A builder reports a delivery; only the claiming key may deliver."""
    from app.models.models import ArchiMateElement
    from app.models.requirement_task import RequirementTask

    task = RequirementTask.query.filter_by(
        id=task_id, organization_id=g.current_org_id
    ).first()
    if task is None:
        return not_found_response("Task")

    # Organisation isolation (ENT-V-5/8): the delivering key's organisation must
    # own the requirement this task was claimed against. A key from another
    # organisation cannot deliver it, and the task is left untouched.
    element = ArchiMateElement.query.filter_by(
        id=task.requirement_element_id, organization_id=g.current_org_id
    ).first()
    if element is None:
        return not_found_response("Requirement")

    if task.holder != g.api_key.label:
        return error_response(
            "This task is not held by this API key.", status_code=403
        )

    data = request.get_json(silent=True) or {}
    now = datetime.utcnow()
    task.status = RequirementTask.DELIVERED
    task.delivered_at = now
    task.commit = data.get("commit")
    task.files = data.get("files")
    task.test = data.get("test")
    task.command = data.get("command")
    task.result_line = data.get("result_line")
    db.session.commit()
    logger.info("builder %s delivered task %s", g.api_key.label, task.id)
    return success_response(
        {
            "task_id": task.id,
            "status": task.status,
            "delivered_at": task.delivered_at.isoformat() + "Z",
        }
    )
