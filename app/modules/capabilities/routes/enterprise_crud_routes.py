"""
Migration: Copied from app/routes/enterprise_crud_routes.py -> app/modules/capabilities/routes/
Date: 2026-02-14 | Relative imports fixed for new location.

Enterprise CRUD Routes

Routes for managing enterprise capabilities, compliance policies, and violations.
Provides full CRUD operations with RBAC enforcement and audit logging.
"""

import logging
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import NotFound
from flask_login import current_user, login_required

from app import db
from app.decorators import audit_log, require_roles
from app.models.business_capabilities import BusinessCapability
from app.datetime_helpers import utcnow
from app.models.compliance_models import CompliancePolicy, ComplianceViolation
from app.services.enterprise_validation_service import EnterpriseValidationService
from app.services.enterprise_audit_log import EnterpriseAuditLog
from app.services.enterprise_search_service import EnterpriseSearchService
from app.middleware.tenant_context import current_org_id
from app.utils.pagination import safe_int_arg
from app.utils.route_guards import load_entity_in_active_org, require_entity_in_active_org

logger = logging.getLogger(__name__)

enterprise_crud_bp = Blueprint("enterprise_crud", __name__, url_prefix="/enterprise")


def _no_active_organisation():
    """Answer for a write when the caller's active organisation is unknown."""
    return jsonify({"success": False, "error": "No active organisation"}), 403


def _empty_page(key, page):
    return jsonify(
        {"success": True, "data": {key: [], "total": 0, "pages": 0, "current_page": page}}
    )


# ============================================================================
# CAPABILITY CRUD OPERATIONS
# ============================================================================


@enterprise_crud_bp.route("/capabilities", methods=["GET"])
@login_required
def list_capabilities():
    """List all capabilities with pagination and filtering."""
    try:
        page = safe_int_arg('page', 1, minimum=1)
        per_page = safe_int_arg('per_page', 20, minimum=1, maximum=500)
        search = request.args.get("search", "", type=str)
        filter_type = request.args.get("type", "", type=str)
        request.args.get("health", "", type=str)

        query = BusinessCapability.query

        # Apply search filter
        if search:
            query = query.filter(
                (BusinessCapability.name.ilike(f"%{search}%"))
                | (BusinessCapability.description.ilike(f"%{search}%"))
            )

        # Apply type filter (maps to category field)
        if filter_type:
            query = query.filter(BusinessCapability.category == filter_type)

        # Sort by name for APQC ordering (01, 02, ... 11, then 1.1, 1.2, etc.)
        query = query.order_by(BusinessCapability.level, BusinessCapability.name)

        # Pagination
        paginated = query.paginate(page=page, per_page=per_page, error_out=False)

        return jsonify(
            {
                "success": True,
                "data": {
                    "capabilities": [cap.to_dict() for cap in paginated.items],
                    "total": paginated.total,
                    "pages": paginated.pages,
                    "current_page": page,
                    "per_page": per_page,
                },
            }
        )
    except Exception as e:
        logger.error(f"Error listing capabilities: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/capabilities/app-counts", methods=["GET"])
@login_required
def capability_app_counts():
    """Return app counts for all capabilities in one query."""
    try:
        from app.models.unified_capability import UnifiedCapability  # noqa: PLC0415
        from app.services.capability_support import support_rows  # noqa: PLC0415

        org_id = current_org_id()
        counts = {}
        if org_id is not None:
            business_id_of = {
                u.id: int(u.source_id)
                for u in UnifiedCapability.query.filter(
                    UnifiedCapability.organization_id == org_id,
                    UnifiedCapability.source_table == "business_capability",
                    UnifiedCapability.retired_into_id.is_(None),
                ).all()
                if str(u.source_id or "").isdigit()
            }
            for row in support_rows(org_id):
                bid = business_id_of.get(row["capability_id"])
                if bid is not None:
                    counts[str(bid)] = counts.get(str(bid), 0) + 1
        return jsonify({"success": True, "counts": counts})
    except Exception as e:
        logger.exception(f"Error getting app counts: {e}")
        return jsonify({"success": False, "error": "Could not load capability app counts"}), 500


@enterprise_crud_bp.route("/reference-catalog", methods=["GET"])
@login_required
def reference_catalog():
    """Reference catalogue — browse ARB-approved / governed solutions as a reuse
    library, so a solution architect can find what's already been solved and
    approved instead of starting from scratch. Filterable by domain and type.
    """
    from app.services.reference_catalog import build_reference_catalog  # noqa: PLC0415

    data = build_reference_catalog(
        domain=(request.args.get("domain") or None),
        solution_type=(request.args.get("type") or None),
        q=(request.args.get("q") or None),
    )
    return render_template("capabilities/reference_catalog.html", **data)


@enterprise_crud_bp.route("/data-freshness", methods=["GET"])
@login_required
def data_freshness_cockpit():
    """Portfolio-wide data-freshness / completeness cockpit — is the repository
    trustworthy? Rolls the per-object Fact Sheet completeness scores up across
    applications and capabilities and surfaces the worst offenders to fix.
    """
    from app.services.data_freshness import build_data_freshness  # noqa: PLC0415

    return render_template("capabilities/data_freshness.html",
                           **build_data_freshness())


@enterprise_crud_bp.route("/capabilities/<int:capability_id>/fact-sheet", methods=["GET"])
@login_required
def capability_fact_sheet(capability_id):
    """Fact Sheet — one consolidated single-source-of-truth page per capability.

    Identity, ownership, maturity (current vs target), strategic weight, the
    applications that realise it, its sub-capabilities, and a link to the impact
    graph — with a completeness score over the key fields.
    """
    from app.services.capability_fact_sheet import (  # noqa: PLC0415
        build_capability_fact_sheet,
    )

    from app.services.capability_type import (  # noqa: PLC0415
        CAPABILITY_TYPE_HELP,
        CAPABILITY_TYPE_LABELS,
    )
    from app.utils.role_access import can_edit_capabilities  # noqa: PLC0415

    cap = load_entity_in_active_org(BusinessCapability, capability_id)
    if not cap:
        abort(404)
    return render_template("capabilities/capability_fact_sheet.html",
                           type_labels=CAPABILITY_TYPE_LABELS,
                           type_help=CAPABILITY_TYPE_HELP,
                           can_edit_type=can_edit_capabilities(current_user),
                           **build_capability_fact_sheet(cap))


@enterprise_crud_bp.route("/capabilities/<int:capability_id>/type", methods=["POST"])
@login_required
def set_capability_type_route(capability_id):
    """Set whether a capability is strategic, operational or supporting."""
    from app.services.capability_fact_sheet import unified_capability_for  # noqa: PLC0415
    from app.services.capability_type import (  # noqa: PLC0415
        CAPABILITY_TYPE_LABELS,
        set_capability_type,
    )
    from app.utils.role_access import can_edit_capabilities  # noqa: PLC0415

    if not can_edit_capabilities(current_user):
        abort(403)
    cap = BusinessCapability.query.filter_by(id=capability_id).first()
    if not cap:
        abort(404)
    unified = unified_capability_for(cap)
    if unified is None:
        abort(404)
    try:
        chosen = set_capability_type(unified, request.form.get("capability_type"))
    except ValueError as exc:
        flash(str(exc), "error")
    else:
        db.session.commit()
        # The map is cached per organisation; it must show the new group straight away.
        from app.extensions.cache import invalidate_cache  # noqa: PLC0415

        invalidate_cache(f"capability_map:*:{cap.organization_id}")
        flash(f"{cap.name} is now {CAPABILITY_TYPE_LABELS[chosen].lower()}.", "success")
    return redirect(url_for("enterprise_crud.capability_fact_sheet", capability_id=cap.id))


@enterprise_crud_bp.route("/capabilities/<int:capability_id>", methods=["GET"])
@login_required
def get_capability(capability_id):
    """Get a specific capability detail."""
    try:
        capability = load_entity_in_active_org(BusinessCapability, capability_id)
        if not capability:
            return jsonify({"success": False, "error": "Capability not found"}), 404

        data = capability.to_dict()
        # The applications are the ones the one support store records, as on the fact sheet.
        from app.services.capability_fact_sheet import realizing_apps  # noqa: PLC0415

        supporting = realizing_apps(capability)
        data["applications"] = supporting
        data["application_count"] = len(supporting)
        return jsonify({"success": True, "data": data})
    except Exception as e:
        logger.error(f"Error getting capability {capability_id}: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


# --------------------------------------------------------------------------- optional fields

def _apply_optional_capability_fields(capability, data):
    """Apply hierarchy / maturity / ownership from a request body.

    Returns a list of validation errors. These fields are what makes a
    capability usable to a business architect -- a capability with no parent
    cannot be placed in the hierarchy, and one with no owner cannot be
    governed -- but the create endpoint silently dropped every one of them, so
    anything the user typed into those boxes was lost without a word.

    A maturity level is only ever written together with an assessment date:
    a level with no date is indistinguishable from an inferred one, and the
    heatmap deliberately renders unassessed capabilities as an em dash.
    """
    errors = []

    if "parent_capability_id" in data:
        raw = data.get("parent_capability_id")
        if raw in (None, "", 0, "0"):
            capability.parent_capability_id = None
        else:
            try:
                parent_id = int(raw)
            except (TypeError, ValueError):
                errors.append("Parent capability id must be a number")
                parent_id = None
            if parent_id is not None:
                parent = BusinessCapability.query.filter_by(id=parent_id).first()
                if parent is None:
                    errors.append("Parent capability not found")
                elif capability.id is not None and parent.id == capability.id:
                    errors.append("A capability cannot be its own parent")
                else:
                    capability.parent_capability_id = parent.id

    for field in ("current_maturity_level", "target_maturity_level"):
        if field not in data:
            continue
        raw = data.get(field)
        if raw in (None, "", "0"):
            setattr(capability, field, None)
            continue
        try:
            value = int(raw)
        except (TypeError, ValueError):
            errors.append(f"{field.replace('_', ' ').capitalize()} must be a number")
            continue
        if not 1 <= value <= 5:
            errors.append(f"{field.replace('_', ' ').capitalize()} must be between 1 and 5")
            continue
        setattr(capability, field, value)

    if capability.current_maturity_level is not None:
        capability.maturity_assessment_date = capability.maturity_assessment_date or utcnow()
        if capability.target_maturity_level is not None:
            capability.maturity_gap = (
                capability.target_maturity_level - capability.current_maturity_level
            )
    else:
        capability.maturity_gap = None

    for field in ("business_owner", "it_owner", "business_domain"):
        if field in data:
            value = (data.get(field) or "").strip()
            setattr(capability, field, value or None)

    # Strategic importance and business value answer "why does this capability
    # matter?" — the columns existed (business_capabilities.py:73-74) but no
    # endpoint wrote them and no form exposed them, so an architect could model a
    # capability yet never record its criticality. Without these, rationalization
    # and investment-priority screens have nothing real to sort on.
    if "strategic_importance" in data:
        raw = (data.get("strategic_importance") or "").strip().lower()
        if raw in ("", "none"):
            capability.strategic_importance = None
        elif raw in ("critical", "high", "medium", "low"):
            capability.strategic_importance = raw
        else:
            errors.append("Strategic importance must be critical, high, medium or low")

    if "business_value" in data:
        raw = data.get("business_value")
        if raw in (None, "", "0"):
            capability.business_value = None
        else:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                errors.append("Business value must be a number")
            else:
                if 1 <= value <= 10:
                    capability.business_value = value
                else:
                    errors.append("Business value must be between 1 and 10")

    return errors


@enterprise_crud_bp.route("/capabilities", methods=["POST"])
@login_required
@require_roles("admin", "architect")
@audit_log("capability_create")
def create_capability():
    """Create a new capability."""
    try:
        data = request.get_json() or {}

        # Validate input
        is_valid, errors = EnterpriseValidationService.validate_capability(data)
        if not is_valid:
            return (
                jsonify({"success": False, "error": "Validation failed", "errors": errors}),
                400,
            )

        # Check if capability name already exists
        existing = BusinessCapability.query.filter_by(name=data["name"]).first()
        if existing:
            return (
                jsonify({"success": False, "error": "Capability with this name already exists"}),
                409,
            )

        # Create capability
        capability = BusinessCapability(
            name=data["name"],
            category=data.get("type") or "operational",
            description=data.get("description", ""),
            level=data.get("level", 1),
        )

        extra_errors = _apply_optional_capability_fields(capability, data)
        if extra_errors:
            return (
                jsonify({"success": False, "error": "Validation failed",
                         "errors": {"capability": extra_errors}}),
                400,
            )

        db.session.add(capability)
        db.session.commit()

        # Audit log
        EnterpriseAuditLog.log_capability_created(
            current_user.id,
            capability.name,
            {"category": capability.category, "level": capability.level},
        )

        logger.info(f"Capability created: {capability.name} (ID: {capability.id})")
        return jsonify({"success": True, "data": capability.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating capability: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/capabilities/<int:capability_id>", methods=["PUT"])
@login_required
@require_roles("admin", "architect")
@audit_log("capability_update")
def update_capability(capability_id):
    """Update an existing capability."""
    try:
        capability = load_entity_in_active_org(BusinessCapability, capability_id)
        if not capability:
            return jsonify({"success": False, "error": "Capability not found"}), 404

        data = request.get_json() or {}

        # Validate input
        is_valid, errors = EnterpriseValidationService.validate_capability(data)
        if not is_valid:
            return (
                jsonify({"success": False, "error": "Validation failed", "errors": errors}),
                400,
            )

        # Check for duplicate name (if name is being changed)
        if "name" in data and data["name"] != capability.name:
            existing = BusinessCapability.query.filter_by(name=data["name"]).first()
            if existing:
                return (
                    jsonify({"success": False, "error": "Capability with this name already exists"}),
                    409,
                )

        # Track changes for audit
        changes = {}
        if "name" in data and data["name"] != capability.name:
            changes["name"] = {"from": capability.name, "to": data["name"]}
            capability.name = data["name"]
        if data.get("type") not in (None, "") and data["type"] != capability.category:
            changes["type"] = {
                "from": capability.category,
                "to": data["type"],
            }
            capability.category = data["type"]
        if "description" in data and data["description"] != capability.description:
            changes["description"] = {"from": capability.description, "to": data["description"]}
            capability.description = data["description"]
        if "level" in data and data["level"] != capability.level:
            changes["level"] = {
                "from": capability.level,
                "to": data["level"],
            }
            capability.level = data["level"]

        extra_errors = _apply_optional_capability_fields(capability, data)
        if extra_errors:
            db.session.rollback()
            return (
                jsonify({"success": False, "error": "Validation failed",
                         "errors": {"capability": extra_errors}}),
                400,
            )

        db.session.commit()

        # Audit log
        if changes:
            EnterpriseAuditLog.log_capability_updated(current_user.id, capability_id, changes)
            logger.info(f"Capability updated: {capability.name} (ID: {capability_id})")

        return jsonify({"success": True, "data": capability.to_dict()})
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating capability {capability_id}: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/capabilities/<int:capability_id>", methods=["DELETE"])
@login_required
@require_roles("admin")
@audit_log("capability_delete")
def delete_capability(capability_id):
    """Delete a capability."""
    try:
        capability = load_entity_in_active_org(BusinessCapability, capability_id)
        if not capability:
            return jsonify({"success": False, "error": "Capability not found"}), 404

        cap_name = capability.name

        db.session.delete(capability)
        db.session.commit()

        # Audit log
        EnterpriseAuditLog.log_capability_deleted(current_user.id, capability_id, cap_name)
        logger.info(f"Capability deleted: {cap_name} (ID: {capability_id})")

        return jsonify({"success": True, "message": "Capability deleted successfully"})
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting capability {capability_id}: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


# ============================================================================
# COMPLIANCE MANAGEMENT OPERATIONS
# ============================================================================


@enterprise_crud_bp.route("/compliance", methods=["GET"])
@login_required
def compliance_dashboard():
    """Compliance statistics for a script; a browser is sent to the compliance dashboard."""
    if request.accept_mimetypes.best_match(["application/json", "text/html"]) == "text/html":
        return redirect(url_for("application_mgmt.compliance_frameworks_dashboard"))
    try:
        org_id = current_org_id()
        if org_id is None:
            return jsonify(
                {
                    "success": True,
                    "data": {
                        "total_policies": 0,
                        "total_violations": 0,
                        "critical_violations": 0,
                        "open_violations": 0,
                        "compliance_score": None,
                    },
                }
            )
        violations = ComplianceViolation.query.filter(ComplianceViolation.organization_id == org_id)
        total_policies = CompliancePolicy.query.filter(
            CompliancePolicy.organization_id == org_id
        ).count()
        total_violations = violations.count()
        critical_violations = violations.filter(ComplianceViolation.severity == "Critical").count()
        open_violations = violations.filter(ComplianceViolation.status == "Open").count()

        # The score is the one the compliance pages show; with no policy there is nothing to score against.
        score = None
        if total_policies:
            from app.models.business_capability import BusinessCapability
            from app.services.compliance.compliance_inheritance_service import ComplianceInheritanceService

            assessments = ComplianceInheritanceService.assess_capabilities(
                [row.id for row in BusinessCapability.query.filter_by(organization_id=org_id)], org_id
            )
            score = ComplianceInheritanceService.portfolio_score(assessments.values())

        return jsonify(
            {
                "success": True,
                "data": {
                    "total_policies": total_policies,
                    "total_violations": total_violations,
                    "critical_violations": critical_violations,
                    "open_violations": open_violations,
                    "compliance_score": score,
                },
            }
        )
    except Exception as e:
        logger.error(f"Error getting compliance dashboard: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/policies", methods=["GET"])
@login_required
def list_compliance_policies():
    """List all compliance policies."""
    try:
        page = safe_int_arg('page', 1, minimum=1)
        per_page = safe_int_arg('per_page', 20, minimum=1, maximum=500)
        filter_type = request.args.get("type", "", type=str)

        org_id = current_org_id()
        if org_id is None:
            return _empty_page("policies", page)
        query = CompliancePolicy.query.filter(CompliancePolicy.organization_id == org_id)

        if filter_type:
            query = query.filter(CompliancePolicy.policy_type == filter_type)

        paginated = query.paginate(page=page, per_page=per_page, error_out=False)

        return jsonify(
            {
                "success": True,
                "data": {
                    "policies": [p.to_dict() for p in paginated.items],
                    "total": paginated.total,
                    "pages": paginated.pages,
                    "current_page": page,
                },
            }
        )
    except Exception as e:
        logger.error(f"Error listing compliance policies: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/policies", methods=["POST"])
@login_required
@require_roles("admin", "compliance_officer")
@audit_log("compliance_policy_create")
def create_compliance_policy():
    """Create a new compliance policy."""
    try:
        org_id = current_org_id()
        if org_id is None:
            return _no_active_organisation()
        data = request.get_json() or {}

        # Validate input
        is_valid, errors = EnterpriseValidationService.validate_compliance_policy(data)
        if not is_valid:
            return (
                jsonify({"success": False, "error": "Validation failed", "errors": errors}),
                400,
            )

        # Check for duplicate
        existing = CompliancePolicy.query.filter_by(
            name=data["name"], organization_id=org_id
        ).first()
        if existing:
            return (
                jsonify({"success": False, "error": "Policy with this name already exists"}),
                409,
            )

        # Create policy
        policy = CompliancePolicy(
            organization_id=org_id,
            name=data["name"],
            policy_type=data.get("type", "NIST"),
            description=data.get("description", ""),
        )

        db.session.add(policy)
        db.session.commit()

        # Audit log
        EnterpriseAuditLog.log_compliance_change(
            current_user.id,
            "policy_created",
            policy.id,
            {"name": policy.name, "type": policy.policy_type},
        )

        logger.info(f"Compliance policy created: {policy.name} (ID: {policy.id})")
        return jsonify({"success": True, "data": policy.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating compliance policy: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/violations", methods=["GET"])
@login_required
def list_compliance_violations():
    """List all compliance violations."""
    try:
        page = safe_int_arg('page', 1, minimum=1)
        per_page = safe_int_arg('per_page', 20, minimum=1, maximum=500)
        filter_severity = request.args.get("severity", "", type=str)
        filter_status = request.args.get("status", "", type=str)

        org_id = current_org_id()
        if org_id is None:
            return _empty_page("violations", page)
        query = ComplianceViolation.query.filter(ComplianceViolation.organization_id == org_id)

        if filter_severity:
            query = query.filter(ComplianceViolation.severity == filter_severity)
        if filter_status:
            query = query.filter(ComplianceViolation.status == filter_status)

        paginated = query.order_by(ComplianceViolation.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify(
            {
                "success": True,
                "data": {
                    "violations": [v.to_dict() for v in paginated.items],
                    "total": paginated.total,
                    "pages": paginated.pages,
                    "current_page": page,
                },
            }
        )
    except Exception as e:
        logger.error(f"Error listing compliance violations: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/violations", methods=["POST"])
@login_required
@require_roles("admin", "compliance_officer")
@audit_log("compliance_violation_create")
def create_compliance_violation():
    """Log a new compliance violation."""
    try:
        org_id = current_org_id()
        if org_id is None:
            return _no_active_organisation()
        data = request.get_json() or {}

        # Validate input
        is_valid, errors = EnterpriseValidationService.validate_compliance_violation(data)
        if not is_valid:
            return (
                jsonify({"success": False, "error": "Validation failed", "errors": errors}),
                400,
            )

        # Verify policy exists
        policy = CompliancePolicy.query.filter(
            CompliancePolicy.id == int(data["policy_id"]),
            CompliancePolicy.organization_id == org_id,
        ).first()
        if not policy:
            return jsonify({"success": False, "error": "Policy not found"}), 404

        # Create violation
        violation = ComplianceViolation(
            organization_id=org_id,
            policy_id=policy.id,
            severity=data.get("severity", "Medium"),
            description=data.get("description", ""),
            status="Open",
        )

        db.session.add(violation)
        db.session.commit()

        # Audit log
        EnterpriseAuditLog.log_violation_logged(
            current_user.id,
            violation.id,
            data.get("severity", "Medium"),
        )

        logger.info(f"Compliance violation logged: {violation.id} for policy {policy.name}")
        return jsonify({"success": True, "data": violation.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating compliance violation: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/violations/<int:violation_id>", methods=["PUT"])
@login_required
@require_roles("admin", "compliance_officer")
@audit_log("compliance_violation_update")
def update_compliance_violation(violation_id):
    """Update compliance violation status."""
    try:
        try:
            violation = require_entity_in_active_org(ComplianceViolation, violation_id)
        except NotFound:
            return jsonify({"success": False, "error": "Violation not found"}), 404

        data = request.get_json() or {}

        # Validate status
        valid_statuses = ["Open", "In Progress", "Resolved"]
        if "status" in data and data["status"] not in valid_statuses:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Invalid status. Must be one of: {', '.join(valid_statuses)}",
                    }
                ),
                400,
            )

        old_status = violation.status
        if "status" in data:
            violation.status = data["status"]
        if "remediation_plan" in data:
            violation.remediation_plan = data["remediation_plan"]

        db.session.commit()

        # Audit log
        if old_status != violation.status:
            EnterpriseAuditLog.log_compliance_change(
                current_user.id,
                "violation_updated",
                violation_id,
                {"status": {"from": old_status, "to": violation.status}},
            )

        logger.info(f"Compliance violation updated: {violation_id} status now {violation.status}")
        return jsonify({"success": True, "data": violation.to_dict()})
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating compliance violation {violation_id}: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


@enterprise_crud_bp.route("/compliance/violations/<int:violation_id>", methods=["DELETE"])
@login_required
@require_roles("admin")
@audit_log("compliance_violation_delete")
def delete_compliance_violation(violation_id):
    """Delete a compliance violation."""
    try:
        try:
            violation = require_entity_in_active_org(ComplianceViolation, violation_id)
        except NotFound:
            return jsonify({"success": False, "error": "Violation not found"}), 404

        db.session.delete(violation)
        db.session.commit()

        # Audit log
        EnterpriseAuditLog.log_compliance_change(
            current_user.id,
            "violation_deleted",
            violation_id,
            {"id": violation_id},
        )

        logger.info(f"Compliance violation deleted: {violation_id}")
        return jsonify({"success": True, "message": "Violation deleted successfully"})
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting compliance violation {violation_id}: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


# ============================================================================
# REQUIREMENT CONFIRMATION (ENT-V-2)
# ============================================================================


@enterprise_crud_bp.route("/requirements/<int:element_id>/confirm", methods=["POST"])
@login_required
def confirm_requirement(element_id):
    """ENT-V-2: a person confirms or rejects a Proposed requirement.

    Sets the requirement's status to Confirmed or Rejected and records who and
    when. This route is session-only (@login_required), so an API key can never
    confirm (Section 36: only a person confirms a requirement). The tenant filter
    scopes the lookup to the signed-in person's organisation, so a person can only
    confirm requirements in their own organisation.
    """
    from datetime import datetime

    from app.models.models import ArchiMateElement

    body = request.get_json(silent=True) or request.form
    decision = str((body.get("decision") if body else "") or "").strip().lower()
    if decision not in ("confirm", "reject"):
        return jsonify({"success": False, "error": "decision must be 'confirm' or 'reject'"}), 400

    element = ArchiMateElement.query.filter_by(id=element_id, type="Requirement").first()
    if element is None:
        return jsonify({"success": False, "error": "Requirement not found"}), 404
    if element.status != "Proposed":
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Only a Proposed requirement can be confirmed or rejected "
                    f"(this one is {element.status}).",
                }
            ),
            409,
        )

    now = datetime.utcnow()
    element.status = "Confirmed" if decision == "confirm" else "Rejected"
    element.last_reviewed_date = now
    element.reviewer_notes = f"{element.status} by user {current_user.id} at {now.isoformat()}Z"
    db.session.commit()
    logger.info("requirement %s %s by user %s", element.id, element.status, current_user.id)
    return jsonify(
        {"success": True, "data": {"id": element.id, "status": element.status}}
    )


# ============================================================================
# SEARCH & REPORTING OPERATIONS
# ============================================================================


@enterprise_crud_bp.route("/search", methods=["GET"])
@login_required
def enterprise_search():
    """Search across capabilities and compliance."""
    try:
        query = request.args.get("q", "", type=str)
        entity_type = request.args.get("type", "all", type=str)  # all, capability, compliance
        page = safe_int_arg('page', 1, minimum=1)
        per_page = safe_int_arg('per_page', 20, minimum=1, maximum=500)

        if not query or len(query) < 2:
            return (
                jsonify({"success": False, "error": "Query must be at least 2 characters"}),
                400,
            )

        results = EnterpriseSearchService.search(query, entity_type, page, per_page)

        return jsonify(
            {
                "success": True,
                "data": results,
            }
        )
    except Exception as e:
        logger.error(f"Error searching: {e}")
        return jsonify({"success": False, "error": "An internal error occurred"}), 500


# ============================================================================
# TPM REPLACEMENT — Requirements Backlog & Traceability Dashboard Pages
# ============================================================================


@enterprise_crud_bp.route("/requirements-backlog", methods=["GET"])
@login_required
def requirements_backlog():
    """Requirements Backlog — TPM replacement lifecycle management page."""
    from app.models.business_capabilities import BusinessCapability as BC
    capabilities = BC.query.order_by(BC.name).all()
    from app.services import result_footer_service
    from app.utils.tenant import current_organization_id

    return render_template(
        "enterprise/requirements_backlog.html", capabilities=capabilities,
        footer=result_footer_service.requirements_backlog_footer(current_organization_id()),
    )


@enterprise_crud_bp.route("/requirements-traceability", methods=["GET"])
@login_required
def requirements_traceability():
    """Requirements Traceability Dashboard — Driver → Goal → Capability → Requirement → Solution → ADM."""
    from app.models.solution_architect_models import SolutionRequirement
    from app.models.business_capabilities import BusinessCapability as BC
    from app.models.archimate_core import ArchiMateElement

    reqs = (
        SolutionRequirement.query
        .order_by(SolutionRequirement.status, SolutionRequirement.id)
        .limit(300)
        .all()
    )
    cap_map = {c.id: c.name for c in BC.query.all()}
    driver_map = {
        d.id: d.name for d in ArchiMateElement.query.filter(
            ArchiMateElement.type == "Driver",
            ArchiMateElement.name.isnot(None), ArchiMateElement.name != "",
        ).all()
    }
    goal_map = {
        g.id: g.name for g in ArchiMateElement.query.filter(
            ArchiMateElement.type.in_(["Goal", "Outcome"]),
            ArchiMateElement.name.isnot(None), ArchiMateElement.name != "",
        ).all()
    }
    caps_json = [{"id": k, "name": v} for k, v in cap_map.items()]
    return render_template(
        "enterprise/requirements_traceability.html",
        requirements=reqs,
        cap_map=cap_map,
        driver_map=driver_map,
        goal_map=goal_map,
        caps_json=caps_json,
    )
