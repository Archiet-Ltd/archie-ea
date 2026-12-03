"""Company profile REST API (Entelim Company Brain, Slice 1).

All routes are behind ``login_required`` and CSRF for writes. The organisation
comes from the session, never the URL; the service re-applies it on every query.
Role checks (Architect edits, Org admin promotes/erases/deletes) live in the
service and surface here as 403.
"""

from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, current_app, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import db
from app.middleware.tenant_context import current_org_id
from app.modules.company_profile.catalogue import (
    COVER_TYPES,
    FIELD_CATALOGUE,
    GROUP_ACCREDITATIONS,
    GROUP_CORE,
    GROUP_FINANCIAL,
)
from app.modules.company_profile.services import profile_service as svc
from app.utils.csrf_helper import require_csrf

company_profile_bp = Blueprint("company_profile", __name__, url_prefix="/company-profile")

_GROUP_TITLES = (
    (GROUP_CORE, "Core business information"),
    (GROUP_ACCREDITATIONS, "Accreditations"),
    (GROUP_FINANCIAL, "Financial information"),
)


def _require_org():
    org_id = current_org_id()
    if not org_id:
        abort(403)
    return org_id


def _actor(org_id):
    return svc.Actor.for_user(current_user, org_id)


def _json():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise svc.ValidationFailed(f"invalid date: {value}")


def _handled(fn):
    """Run ``fn`` and commit; map service errors to HTTP, rolling back on any failure."""
    try:
        result = fn()
        db.session.commit()
        return result
    except svc.EntityRequired as exc:
        db.session.rollback()
        return jsonify({"error": str(exc), "legal_entity_ids": exc.entity_ids}), exc.status
    except svc.ProfileError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), exc.status
    except Exception:
        db.session.rollback()
        current_app.logger.exception("company profile request failed")
        return jsonify({"error": "The request could not be completed."}), 500


@company_profile_bp.route("/", methods=["GET"])
@login_required
def console():
    _require_org()
    specs = [s for s in FIELD_CATALOGUE.values() if not s.personal]
    groups = [
        {"title": title, "fields": [s for s in specs if s.group == group]}
        for group, title in _GROUP_TITLES
    ]
    return render_template(
        "company_profile/console.html",
        groups=[g_ for g_ in groups if g_["fields"]],
        labels={s.key: s.label for s in FIELD_CATALOGUE.values()},
        cover_types=COVER_TYPES,
    )


@company_profile_bp.route("/api/entities", methods=["GET"])
@login_required
def entities():
    org_id = _require_org()
    return jsonify(
        [
            {"id": e.id, "legal_name": e.legal_name, "jurisdiction": e.jurisdiction, "registration_number": e.registration_number}
            for e in svc.list_entities(org_id)
        ]
    )


@company_profile_bp.route("/api/entities", methods=["POST"])
@login_required
@require_csrf
def create_entity():
    org_id = _require_org()
    data = _json()

    def run():
        entity = svc.create_entity(
            org_id,
            _actor(org_id),
            data.get("legal_name"),
            data.get("jurisdiction"),
            data.get("registration_number"),
            data.get("stale_after_days"),
        )
        return jsonify({"id": entity.id, "legal_name": entity.legal_name}), 201

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>", methods=["DELETE"])
@login_required
@require_csrf
def delete_entity(entity_id):
    org_id = _require_org()

    def run():
        svc.delete_entity(org_id, _actor(org_id), entity_id)
        return jsonify({"success": True})

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/profile", methods=["GET"])
@login_required
def profile(entity_id):
    org_id = _require_org()

    def run():
        svc.require_edit(_actor(org_id))
        return jsonify(svc.read_admin(org_id, entity_id))

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/facts/<key>", methods=["PUT"])
@login_required
@require_csrf
def put_fact(entity_id, key):
    org_id = _require_org()
    data = _json()

    def run():
        fact = svc.set_fact(
            org_id,
            _actor(org_id),
            entity_id,
            key,
            data.get("value"),
            source=data.get("source"),
            person_ref=data.get("person_ref"),
            confirm=bool(data.get("confirm")),
        )
        return jsonify({"key": fact.key, "visibility": fact.visibility, "confirmed": fact.confirmed_at is not None})

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/facts/<key>/confirm", methods=["POST"])
@login_required
@require_csrf
def confirm_fact(entity_id, key):
    org_id = _require_org()
    data = _json()

    def run():
        fact = svc.confirm_fact(org_id, _actor(org_id), entity_id, key, data.get("source"), data.get("person_ref"))
        return jsonify({"key": fact.key, "confirmed_at": fact.confirmed_at.isoformat()})

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/facts/<key>/visibility", methods=["PUT"])
@login_required
@require_csrf
def put_fact_visibility(entity_id, key):
    org_id = _require_org()
    data = _json()

    def run():
        fact = svc.set_fact_visibility(
            org_id, _actor(org_id), entity_id, key, data.get("visibility"), data.get("person_ref")
        )
        return jsonify({"key": fact.key, "visibility": fact.visibility})

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/insurance", methods=["POST"])
@login_required
@require_csrf
def post_insurance(entity_id):
    org_id = _require_org()
    data = _json()

    def run():
        cover = svc.add_insurance(
            org_id,
            _actor(org_id),
            entity_id,
            data.get("cover_type"),
            data.get("insurer"),
            policy_number=data.get("policy_number"),
            indemnity_limit=data.get("indemnity_limit"),
            currency=data.get("currency") or "GBP",
            start_date=_date(data.get("start_date")),
            expiry_date=_date(data.get("expiry_date")),
            certificate_ref=data.get("certificate_ref"),
            source=data.get("source"),
            confirm=bool(data.get("confirm")),
        )
        return jsonify({"id": cover.id}), 201

    return _handled(run)


@company_profile_bp.route("/api/insurance/<int:cover_id>/visibility", methods=["PUT"])
@login_required
@require_csrf
def put_insurance_visibility(cover_id):
    org_id = _require_org()
    data = _json()

    def run():
        cover = svc.set_insurance_visibility(org_id, _actor(org_id), cover_id, data.get("visibility"))
        return jsonify({"id": cover.id, "visibility": cover.visibility})

    return _handled(run)


@company_profile_bp.route("/api/insurance/<int:cover_id>/confirm", methods=["POST"])
@login_required
@require_csrf
def confirm_insurance(cover_id):
    org_id = _require_org()
    data = _json()

    def run():
        cover = svc.confirm_insurance(org_id, _actor(org_id), cover_id, data.get("source"))
        return jsonify({"id": cover.id, "confirmed_at": cover.confirmed_at.isoformat()})

    return _handled(run)


@company_profile_bp.route("/api/entities/<int:entity_id>/people/<person_ref>/erase", methods=["POST"])
@login_required
@require_csrf
def erase_person(entity_id, person_ref):
    org_id = _require_org()

    def run():
        return jsonify(svc.erase_person(org_id, _actor(org_id), entity_id, person_ref))

    return _handled(run)


@company_profile_bp.route("/api/preview", methods=["GET"])
@login_required
def preview():
    """What a public or shared reader would see for this organisation right now."""
    org_id = _require_org()
    scope = request.args.get("scope", svc.SCOPE_PUBLIC)
    entity_id = request.args.get("entity_id", type=int)

    def run():
        svc.require_edit(_actor(org_id))
        return jsonify(svc.read_profile(org_id, scope, entity_id))

    return _handled(run)


@company_profile_bp.route("/api/audit", methods=["GET"])
@login_required
def audit():
    org_id = _require_org()
    actor = _actor(org_id)
    if not actor.is_org_admin:
        return jsonify({"error": "this action needs the Org admin role"}), 403
    entity_id = request.args.get("entity_id", type=int)
    return jsonify(
        [
            {
                "id": a.id,
                "legal_entity_id": a.legal_entity_id,
                "subject_type": a.subject_type,
                "subject_key": a.subject_key,
                "action": a.action,
                "actor_kind": a.actor_kind,
                "actor_user_id": a.actor_user_id,
                "occurred_at": a.occurred_at.isoformat(),
                "old_value": a.old_value,
                "new_value": a.new_value,
                "person_ref": a.person_ref,
            }
            for a in svc.list_audit(org_id, entity_id)
        ]
    )
