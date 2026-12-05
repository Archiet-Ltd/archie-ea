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

ALLOWED_RELATIONSHIP_KINDS = {
    "association",
    "composition",
    "aggregation",
    "assignment",
    "realization",
    "serving",
    "access",
    "influence",
    "trigger",
    "flow",
    "specialization",
}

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
    """The organisation that owns verifier tasks.

    Read from ``IFIOK_VERIFIER_ORG_ID`` in app config; there is no built-in
    organisation number and no fallback to a literal. When the setting is None
    the write path is not configured, but ``require_verifier_org`` has already
    rejected the request with 403 before any handler runs.
    """
    return current_app.config.get("IFIOK_VERIFIER_ORG_ID")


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
    return {
        "id": element.id,
        "name": element.name,
        "description": element.description,
        "type": element.type,
        "layer": element.layer,
        "status": element.status,
        "source_kind": element.source_kind,
        "source_ref": element.source_ref,
        "source_label": element.source_label,
    }


def _link_json(relationship):
    data = {
        "id": relationship.id,
        "source_id": relationship.source_id,
        "target_id": relationship.target_id,
        "relationship_type": relationship.type,
        "description": relationship.description,
    }
    if hasattr(relationship, "organization_id"):
        data["organization_id"] = relationship.organization_id
    return data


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
    from app.models.archimate_core import ArchiMateElement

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
    """Store a verifier-posted Gap in the layer the element forms use."""
    from app.services.archimate_backbone import create_backbone_element
    from app.services.archimate_validity_service import _TYPE_LAYER, _normalize_type

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return validation_error_response({"name": "a gap name is required"})

    gap_layer = _TYPE_LAYER.get(_normalize_type("Gap"))
    if gap_layer is None:
        return error_response(
            "No layer is configured for Gap elements.", status_code=500
        )

    element = create_backbone_element(
        element_type="Gap",
        layer=gap_layer,
        name=name[:500],
        description=data.get("description") or name,
        organization_id=g.current_org_id,
    )
    element.status = "Proposed"
    element.source_kind = "assistant"
    element.source_ref = str(data.get("source_ref") or g.api_key.label)
    element.source_label = g.api_key.label
    db.session.commit()

    logger.info("verifier posted Gap id=%s org=%s", element.id, g.current_org_id)
    return success_response(_gap_json(element), status_code=201)


@verifier_bp.route("/gaps", methods=["GET"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def list_gaps():
    """List Gap elements in the key's organisation."""
    from app.models.archimate_core import ArchiMateElement

    elements = (
        ArchiMateElement.query.filter_by(
            type="Gap", organization_id=g.current_org_id
        )
        .order_by(ArchiMateElement.id.desc())
        .limit(500)
        .all()
    )
    return success_response([_gap_json(e) for e in elements])


@verifier_bp.route("/links", methods=["POST"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def post_link():
    """Create a relationship between two elements in the key's organisation."""
    from app.models.archimate_core import ArchiMateElement, ArchiMateRelationship

    data = request.get_json(silent=True) or {}
    source_id = data.get("source_id")
    target_id = data.get("target_id")
    if source_id is None or target_id is None:
        return validation_error_response(
            {"source_id": "required", "target_id": "required"}
        )

    try:
        source_id = int(source_id)
        target_id = int(target_id)
    except (TypeError, ValueError):
        return validation_error_response(
            {"source_id": "must be an integer", "target_id": "must be an integer"}
        )

    kind = (data.get("kind") or data.get("relationship_type") or "association").strip()
    if kind not in ALLOWED_RELATIONSHIP_KINDS:
        return validation_error_response(
            {"kind": f"must be one of {sorted(ALLOWED_RELATIONSHIP_KINDS)}"}
        )

    if source_id == target_id:
        return validation_error_response(
            {"target_id": "source and target must be different elements"}
        )

    source = ArchiMateElement.query.filter_by(
        id=source_id, organization_id=g.current_org_id
    ).first()
    if source is None:
        return not_found_response("Source element")

    target = ArchiMateElement.query.filter_by(
        id=target_id, organization_id=g.current_org_id
    ).first()
    if target is None:
        return not_found_response("Target element")

    existing = ArchiMateRelationship.query.filter_by(
        source_id=source_id, target_id=target_id, type=kind
    ).first()
    if existing is not None:
        return success_response(_link_json(existing), status_code=200)

    relationship = ArchiMateRelationship(
        source_id=source_id,
        target_id=target_id,
        type=kind,
        description=data.get("description"),
    )
    db.session.add(relationship)
    db.session.commit()

    logger.info(
        "verifier posted link id=%s source=%s target=%s kind=%s org=%s",
        relationship.id,
        source_id,
        target_id,
        kind,
        g.current_org_id,
    )
    return success_response(_link_json(relationship), status_code=201)


@verifier_bp.route("/verdicts", methods=["POST"])
@api_key_auth
@require_scope(VERIFIER_SCOPE)
@require_verifier_org
def post_verdict():
    """Record the verifier's verdict (Verified|Failed) on a requirement."""
    from app.models.archimate_core import ArchiMateElement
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
    from app.models.archimate_core import ArchiMateElement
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
    from app.models.archimate_core import ArchiMateElement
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
