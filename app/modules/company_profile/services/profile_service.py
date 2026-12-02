"""Company profile service: every read and write of the seller profile goes through here.

Requirements ECB-01..06, 20, 21, 30, 31, 32.

Failure behaviour (RL-39) is explicit and fail-closed:

* unknown or foreign legal entity            -> ``NotFound`` (never another org's row)
* several entities and none named on a read  -> ``EntityRequired`` (ids only)
* missing confirmation timestamp             -> the fact is treated as stale and never leaves
* a caller below the needed role             -> ``PermissionDenied``
* a promotion lacking source or confirmation -> ``ValidationFailed``

Every query carries ``organization_id`` explicitly: the ORM tenant filter is a
no-op outside a request (CLI, tests, token reads), so it cannot be the only guard.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from app.datetime_helpers import utcnow
from app.extensions import db
from app.models.company_profile import (
    DEFAULT_STALE_AFTER_DAYS,
    OUTBOUND_VISIBILITIES,
    VISIBILITIES,
    VISIBILITY_PRIVATE,
    VISIBILITY_PUBLIC,
    VISIBILITY_SHARED,
    InsuranceCover,
    LegalEntity,
    ProfileAuditLog,
    ProfileFact,
)
from app.modules.company_profile.catalogue import (
    COVER_TYPES,
    FIELD_CATALOGUE,
    REDACTED,
    REQUIRED_KEYS,
    VAT_NOT_REGISTERED,
    VAT_NOT_REGISTERED_TEXT,
    VAT_REGISTERED,
    VAT_STATUSES,
)

SCOPE_PUBLIC = "public"
SCOPE_SHARED = "shared"
_SCOPE_VISIBILITIES = {
    SCOPE_PUBLIC: (VISIBILITY_PUBLIC,),
    SCOPE_SHARED: (VISIBILITY_SHARED, VISIBILITY_PUBLIC),
}

_PERSON_REF = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ProfileError(Exception):
    status = 400


class PermissionDenied(ProfileError):
    status = 403


class NotFound(ProfileError):
    status = 404


class ValidationFailed(ProfileError):
    status = 422


class EntityRequired(ProfileError):
    """More than one legal entity exists and the caller did not name one."""

    status = 409

    def __init__(self, entity_ids):
        super().__init__("legal_entity_id is required: this organisation has several legal entities")
        self.entity_ids = entity_ids


@dataclass(frozen=True)
class Actor:
    """Who is acting, and what the organisation's roles allow them to do."""

    user_id: Optional[int]
    can_edit: bool
    is_org_admin: bool
    kind: str = "user"  # "user", or "assistant" for an approved assistant proposal

    @classmethod
    def for_user(cls, user, org_id, kind="user"):
        from app.services.rbac_service import rbac_service

        return cls(
            user_id=user.id,
            can_edit=bool(rbac_service.can_edit(org_id, user.id) or rbac_service.is_org_admin(user, org_id)),
            is_org_admin=bool(rbac_service.is_org_admin(user, org_id)),
            kind=kind,
        )


# ── helpers ───────────────────────────────────────────────────────────────────


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _require_edit(actor: Actor):
    if not actor.can_edit:
        raise PermissionDenied("editing the company profile needs the Architect or Org admin role")


def _require_admin(actor: Actor):
    if not actor.is_org_admin:
        raise PermissionDenied("this action needs the Org admin role")


def require_edit(actor: Actor):
    _require_edit(actor)


def _require_admin_if_outbound(actor: Actor, row):
    """Changing the content of a shared or public row publishes it, so it is an Org admin action."""
    if row.visibility in OUTBOUND_VISIBILITIES:
        _require_admin(actor)


def _positive_days(value) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise ValidationFailed("stale_after_days must be a whole number")
    if days < 1:
        raise ValidationFailed("stale_after_days must be at least 1")
    return days


def _entity(org_id: int, entity_id: int) -> LegalEntity:
    entity = LegalEntity.query.filter(
        LegalEntity.organization_id == org_id, LegalEntity.id == entity_id
    ).first()
    if entity is None:
        raise NotFound("legal entity not found")
    return entity


def _fact(org_id: int, entity_id: int, key: str, person_ref: Optional[str]) -> Optional[ProfileFact]:
    query = ProfileFact.query.filter(
        ProfileFact.organization_id == org_id,
        ProfileFact.legal_entity_id == entity_id,
        ProfileFact.key == key,
    )
    if person_ref is None:
        query = query.filter(ProfileFact.person_ref.is_(None))
    else:
        query = query.filter(ProfileFact.person_ref == person_ref)
    return query.first()


def _audit(org_id, entity_id, subject_type, subject_key, action, actor, old=None, new=None, person_ref=None):
    db.session.add(
        ProfileAuditLog(
            organization_id=org_id,
            legal_entity_id=entity_id,
            subject_type=subject_type,
            subject_key=subject_key,
            action=action,
            actor_kind=actor.kind,
            actor_user_id=actor.user_id,
            occurred_at=utcnow(),
            old_value=old,
            new_value=new,
            person_ref=person_ref,
            is_personal=person_ref is not None,
        )
    )


def is_stale(confirmed_at: Optional[datetime], window_days: int, now: Optional[datetime] = None) -> bool:
    """A fact with no confirmation timestamp is stale (fail closed)."""
    confirmed = _aware(confirmed_at)
    if confirmed is None:
        return True
    return (now or utcnow()) - confirmed > timedelta(days=window_days)


def _check_visibility(visibility: str):
    if visibility not in VISIBILITIES:
        raise ValidationFailed(f"visibility must be one of {', '.join(VISIBILITIES)}")


def _check_promotable(source, confirmed_at, confirmed_by_user_id):
    if not (source and str(source).strip()):
        raise ValidationFailed("a source citation is required before a field can be shared or public")
    if confirmed_at is None or confirmed_by_user_id is None:
        raise ValidationFailed("the field must be confirmed by a named person before it can be shared or public")


def _normalise_value(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True)


# ── legal entities (ECB-30) ───────────────────────────────────────────────────


def create_entity(org_id, actor, legal_name, jurisdiction=None, registration_number=None, stale_after_days=None):
    _require_edit(actor)
    if not (isinstance(legal_name, str) and legal_name.strip()):
        raise ValidationFailed("legal_name is required")
    days = _positive_days(stale_after_days) if stale_after_days is not None else DEFAULT_STALE_AFTER_DAYS
    entity = LegalEntity(
        organization_id=org_id,
        legal_name=legal_name.strip(),
        jurisdiction=jurisdiction,
        registration_number=registration_number,
        stale_after_days=days,
    )
    db.session.add(entity)
    db.session.flush()
    _audit(org_id, entity.id, "entity", entity.legal_name, "create", actor, new=entity.legal_name)
    return entity


def list_entities(org_id):
    return (
        LegalEntity.query.filter(LegalEntity.organization_id == org_id).order_by(LegalEntity.id.asc()).all()
    )


def delete_entity(org_id, actor, entity_id):
    _require_admin(actor)
    entity = _entity(org_id, entity_id)
    for row in ProfileAuditLog.query.filter(
        ProfileAuditLog.organization_id == org_id,
        ProfileAuditLog.legal_entity_id == entity.id,
        ProfileAuditLog.is_personal.is_(True),
    ).all():
        if row.old_value is not None:
            row.old_value = REDACTED
        if row.new_value is not None:
            row.new_value = REDACTED
    _audit(org_id, entity.id, "entity", entity.legal_name, "delete", actor, old=entity.legal_name)
    db.session.delete(entity)
    db.session.flush()


# ── facts (ECB-01, 03, 05) ────────────────────────────────────────────────────


def set_fact(org_id, actor, entity_id, key, value, source=None, person_ref=None, confirm=False):
    """Create or change one field. Editing clears the confirmation unless ``confirm`` is set."""
    _require_edit(actor)
    entity = _entity(org_id, entity_id)
    spec = FIELD_CATALOGUE.get(key)
    if spec is None:
        raise ValidationFailed(f"unknown profile field: {key}")
    if spec.personal:
        if not person_ref or not _PERSON_REF.match(person_ref):
            raise ValidationFailed("personal fields need an opaque person_ref (letters, digits, - and _ only)")
    elif person_ref is not None:
        raise ValidationFailed(f"{key} is not a personal field and takes no person_ref")
    if key == "vat_status":
        value = _validate_vat(value)
    text = _normalise_value(value)

    fact = _fact(org_id, entity.id, key, person_ref)
    now = utcnow()
    if fact is None:
        fact = ProfileFact(
            organization_id=org_id,
            legal_entity_id=entity.id,
            group=spec.group,
            key=key,
            person_ref=person_ref,
            visibility=VISIBILITY_PRIVATE,
        )
        db.session.add(fact)
        old, action = None, "create"
    else:
        _require_admin_if_outbound(actor, fact)
        old, action = fact.value, "update"
        if old == text and not source and not confirm:
            return fact
    fact.value = text
    if source is not None:
        fact.source = source
    if confirm:
        if not (fact.source and fact.source.strip()):
            raise ValidationFailed("a source citation is required to confirm a field")
        fact.confirmed_at = now
        fact.confirmed_by_user_id = actor.user_id
    else:
        fact.confirmed_at = None
        fact.confirmed_by_user_id = None
    db.session.flush()
    _audit(org_id, entity.id, "fact", key, action, actor, old=old, new=text, person_ref=person_ref)
    return fact


def confirm_fact(org_id, actor, entity_id, key, source=None, person_ref=None):
    _require_edit(actor)
    entity = _entity(org_id, entity_id)
    fact = _fact(org_id, entity.id, key, person_ref)
    if fact is None:
        raise NotFound("no such field to confirm")
    _require_admin_if_outbound(actor, fact)
    if source:
        fact.source = source
    if not (fact.source and fact.source.strip()):
        raise ValidationFailed("a source citation is required to confirm a field")
    fact.confirmed_at = utcnow()
    fact.confirmed_by_user_id = actor.user_id
    db.session.flush()
    _audit(org_id, entity.id, "fact", key, "confirm", actor, person_ref=person_ref)
    return fact


def set_fact_visibility(org_id, actor, entity_id, key, visibility, person_ref=None):
    _check_visibility(visibility)
    entity = _entity(org_id, entity_id)
    fact = _fact(org_id, entity.id, key, person_ref)
    if fact is None:
        raise NotFound("no such field")
    return _apply_visibility(org_id, actor, entity.id, "fact", key, fact, visibility, person_ref)


def _apply_visibility(org_id, actor, entity_id, subject_type, subject_key, row, visibility, person_ref=None):
    previous = row.visibility
    if previous == visibility:
        return row
    if visibility in OUTBOUND_VISIBILITIES or previous in OUTBOUND_VISIBILITIES:
        _require_admin(actor)
    else:
        _require_edit(actor)
    if visibility in OUTBOUND_VISIBILITIES:
        _check_promotable(row.source, row.confirmed_at, row.confirmed_by_user_id)
    row.visibility = visibility
    db.session.flush()
    _audit(org_id, entity_id, subject_type, subject_key, "visibility", actor, old=previous, new=visibility, person_ref=person_ref)
    return row


def _validate_vat(value):
    """VAT is either a number, or an explicit "not registered". Anything else is unrecorded."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValidationFailed("vat_status must be an object with a status")
    if not isinstance(value, dict) or value.get("status") not in VAT_STATUSES:
        raise ValidationFailed(f"vat_status.status must be one of {', '.join(VAT_STATUSES)}")
    if value["status"] == VAT_REGISTERED:
        number = (value.get("number") or "").strip()
        if not number:
            raise ValidationFailed("a VAT number is required when VAT status is registered")
        return {"status": VAT_REGISTERED, "number": number}
    return {"status": VAT_NOT_REGISTERED}


# ── insurance (ECB-02) ────────────────────────────────────────────────────────


def _money(value):
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValidationFailed("indemnity_limit must be a number")
    if not amount.is_finite():
        raise ValidationFailed("indemnity_limit must be a number")
    if amount < 0:
        raise ValidationFailed("indemnity_limit cannot be negative")
    return amount


def _money_text(value):
    return None if value is None else str(Decimal(str(value)).quantize(Decimal("0.01")))


def add_insurance(
    org_id,
    actor,
    entity_id,
    cover_type,
    insurer,
    policy_number=None,
    indemnity_limit=None,
    currency="GBP",
    start_date=None,
    expiry_date=None,
    certificate_ref=None,
    source=None,
    confirm=False,
):
    _require_edit(actor)
    entity = _entity(org_id, entity_id)
    if cover_type not in COVER_TYPES:
        raise ValidationFailed(f"cover_type must be one of {', '.join(COVER_TYPES)}")
    if not (isinstance(insurer, str) and insurer.strip()):
        raise ValidationFailed("insurer is required")
    if start_date and expiry_date and expiry_date < start_date:
        raise ValidationFailed("expiry_date is before start_date")
    cover = InsuranceCover(
        organization_id=org_id,
        legal_entity_id=entity.id,
        cover_type=cover_type,
        insurer=insurer.strip(),
        policy_number=policy_number,
        indemnity_limit=_money(indemnity_limit),
        currency=currency or "GBP",
        start_date=start_date,
        expiry_date=expiry_date,
        certificate_ref=certificate_ref,
        visibility=VISIBILITY_PRIVATE,
        source=source,
    )
    if confirm:
        if not (source and source.strip()):
            raise ValidationFailed("a source citation is required to confirm an insurance entry")
        cover.confirmed_at = utcnow()
        cover.confirmed_by_user_id = actor.user_id
    db.session.add(cover)
    db.session.flush()
    _audit(org_id, entity.id, "insurance", f"{cover_type}:{cover.id}", "create", actor, new=insurer.strip())
    return cover


def _cover(org_id, cover_id) -> InsuranceCover:
    cover = InsuranceCover.query.filter(
        InsuranceCover.organization_id == org_id, InsuranceCover.id == cover_id
    ).first()
    if cover is None:
        raise NotFound("insurance entry not found")
    return cover


def set_insurance_visibility(org_id, actor, cover_id, visibility):
    _check_visibility(visibility)
    cover = _cover(org_id, cover_id)
    if visibility in OUTBOUND_VISIBILITIES and not (
        cover.start_date and cover.expiry_date and cover.certificate_ref
    ):
        raise ValidationFailed("an insurance entry needs a start date, expiry date and certificate before it can be shared or public")
    return _apply_visibility(
        org_id, actor, cover.legal_entity_id, "insurance", f"{cover.cover_type}:{cover.id}", cover, visibility
    )


def confirm_insurance(org_id, actor, cover_id, source=None):
    _require_edit(actor)
    cover = _cover(org_id, cover_id)
    _require_admin_if_outbound(actor, cover)
    if source:
        cover.source = source
    if not (cover.source and cover.source.strip()):
        raise ValidationFailed("a source citation is required to confirm an insurance entry")
    cover.confirmed_at = utcnow()
    cover.confirmed_by_user_id = actor.user_id
    db.session.flush()
    _audit(org_id, cover.legal_entity_id, "insurance", f"{cover.cover_type}:{cover.id}", "confirm", actor)
    return cover


# ── reads (ECB-04, 06, 03, 30) ────────────────────────────────────────────────


def _select_entity(org_id, entity_id):
    if entity_id is not None:
        return _entity(org_id, entity_id)
    entities = list_entities(org_id)
    if not entities:
        raise NotFound("this organisation has no legal entity")
    if len(entities) > 1:
        raise EntityRequired([e.id for e in entities])
    return entities[0]


def _vat_for_read(fact: ProfileFact):
    try:
        data = json.loads(fact.value or "")
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("status") == VAT_REGISTERED and data.get("number"):
        return data["number"]
    if data.get("status") == VAT_NOT_REGISTERED:
        return VAT_NOT_REGISTERED_TEXT
    return None


def read_profile(org_id, scope, entity_id=None, now=None):
    """What a caller with ``scope`` may see: only matching visibility, only fresh, one entity.

    ``scope`` is ``public`` (public reads and the open web) or ``shared``
    (owner-consented share-code, bid or extension reads: shared and public).
    """
    allowed = _SCOPE_VISIBILITIES.get(scope)
    if allowed is None:
        raise ValidationFailed("scope must be 'public' or 'shared'")
    now = now or utcnow()
    entity = _select_entity(org_id, entity_id)
    window = entity.stale_after_days or DEFAULT_STALE_AFTER_DAYS

    facts: dict[str, Any] = {}
    people: dict[str, dict[str, Any]] = {}
    rows = ProfileFact.query.filter(
        ProfileFact.organization_id == org_id,
        ProfileFact.legal_entity_id == entity.id,
        ProfileFact.visibility.in_(allowed),
    ).order_by(ProfileFact.key.asc(), ProfileFact.id.asc()).all()
    for fact in rows:
        if is_stale(fact.confirmed_at, window, now):
            continue
        value = _vat_for_read(fact) if fact.key == "vat_status" else fact.value
        if value is None:
            continue
        if fact.person_ref:
            people.setdefault(fact.person_ref, {})[fact.key] = value
        else:
            facts[fact.key] = value

    insurance = []
    today = now.date()
    covers = InsuranceCover.query.filter(
        InsuranceCover.organization_id == org_id,
        InsuranceCover.legal_entity_id == entity.id,
        InsuranceCover.visibility.in_(allowed),
    ).order_by(InsuranceCover.id.asc()).all()
    for cover in covers:
        if is_stale(cover.confirmed_at, window, now):
            continue
        if cover.expiry_date is None or cover.expiry_date < today:
            continue
        insurance.append(
            {
                "cover_type": cover.cover_type,
                "insurer": cover.insurer,
                "policy_number": cover.policy_number,
                "indemnity_limit": _money_text(cover.indemnity_limit),
                "currency": cover.currency,
                "start_date": cover.start_date.isoformat() if cover.start_date else None,
                "expiry_date": cover.expiry_date.isoformat(),
                "certificate_ref": cover.certificate_ref,
            }
        )
    return {"legal_entity_id": entity.id, "scope": scope, "facts": facts, "people": people, "insurance": insurance}


def read_admin(org_id, entity_id):
    """The owner's full view: every field with its visibility, provenance and staleness."""
    entity = _entity(org_id, entity_id)
    window = entity.stale_after_days or DEFAULT_STALE_AFTER_DAYS
    now = utcnow()
    facts = ProfileFact.query.filter(
        ProfileFact.organization_id == org_id, ProfileFact.legal_entity_id == entity.id
    ).order_by(ProfileFact.key.asc(), ProfileFact.id.asc()).all()
    recorded = {f.key for f in facts if f.person_ref is None}
    return {
        "legal_entity_id": entity.id,
        "legal_name": entity.legal_name,
        "stale_after_days": window,
        "missing_required": [key for key in REQUIRED_KEYS if key not in recorded],
        "facts": [
            {
                "key": f.key,
                "group": f.group,
                "person_ref": f.person_ref,
                "value": f.value,
                "visibility": f.visibility,
                "source": f.source,
                "confirmed_at": _aware(f.confirmed_at).isoformat() if f.confirmed_at else None,
                "confirmed_by_user_id": f.confirmed_by_user_id,
                "stale": is_stale(f.confirmed_at, window, now),
            }
            for f in facts
        ],
        "insurance": [
            {
                "id": c.id,
                "cover_type": c.cover_type,
                "insurer": c.insurer,
                "policy_number": c.policy_number,
                "indemnity_limit": _money_text(c.indemnity_limit),
                "currency": c.currency,
                "start_date": c.start_date.isoformat() if c.start_date else None,
                "expiry_date": c.expiry_date.isoformat() if c.expiry_date else None,
                "certificate_ref": c.certificate_ref,
                "visibility": c.visibility,
                "stale": is_stale(c.confirmed_at, window, now),
                "expired": bool(c.expiry_date and c.expiry_date < date.today()),
            }
            for c in InsuranceCover.query.filter(
                InsuranceCover.organization_id == org_id, InsuranceCover.legal_entity_id == entity.id
            ).order_by(InsuranceCover.expiry_date.asc()).all()
        ],
    }


def list_audit(org_id, entity_id=None):
    query = ProfileAuditLog.query.filter(ProfileAuditLog.organization_id == org_id)
    if entity_id is not None:
        query = query.filter(ProfileAuditLog.legal_entity_id == entity_id)
    return query.order_by(ProfileAuditLog.id.asc()).all()


# ── erasure (ECB-32) ──────────────────────────────────────────────────────────


def erase_person(org_id, actor, entity_id, person_ref):
    """UK GDPR Art. 17: delete the person's live values; redact them in the audit trail.

    Audit rows are kept (who, what, when) but any prior or new value that
    belonged to the person is replaced by the redaction marker.
    """
    _require_admin(actor)
    entity = _entity(org_id, entity_id)
    if not person_ref or not _PERSON_REF.match(person_ref):
        raise ValidationFailed("person_ref is required")
    deleted = ProfileFact.query.filter(
        ProfileFact.organization_id == org_id,
        ProfileFact.legal_entity_id == entity.id,
        ProfileFact.person_ref == person_ref,
    ).delete(synchronize_session=False)
    redacted = 0
    for row in ProfileAuditLog.query.filter(
        ProfileAuditLog.organization_id == org_id,
        ProfileAuditLog.legal_entity_id == entity.id,
        ProfileAuditLog.person_ref == person_ref,
        ProfileAuditLog.is_personal.is_(True),
    ).all():
        if row.old_value is not None:
            row.old_value = REDACTED
        if row.new_value is not None:
            row.new_value = REDACTED
        redacted += 1
    db.session.flush()
    _audit(org_id, entity.id, "person", "erasure", "erase", actor, person_ref=person_ref)
    return {"facts_deleted": deleted, "audit_rows_redacted": redacted}
