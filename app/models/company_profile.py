"""Seller-side company profile: the evidenced facts an organisation states about itself.

Requirements ECB-01..06, 20, 21, 30, 31, 32 (Entelim Company Brain, Slice 1).

This is deliberately separate from the buyer-side Vendor/Procurement module: a
supplier profile describes *this* organisation as a seller; a Vendor row
describes someone this organisation buys from.

Every fact carries a visibility (default ``private``), a source citation and a
confirmation (who, when). The same record never answers two ways: reads go
through ``app/modules/company_profile/services/profile_service.py``.
"""

from __future__ import annotations

from app.datetime_helpers import utcnow
from app.extensions import db
from app.models.mixins import TenantMixin

VISIBILITY_PRIVATE = "private"
VISIBILITY_INTERNAL = "internal"
VISIBILITY_SHARED = "shared"
VISIBILITY_PUBLIC = "public"
VISIBILITIES = (VISIBILITY_PRIVATE, VISIBILITY_INTERNAL, VISIBILITY_SHARED, VISIBILITY_PUBLIC)
#: Visibilities that leave the organisation and therefore need provenance.
OUTBOUND_VISIBILITIES = (VISIBILITY_SHARED, VISIBILITY_PUBLIC)

DEFAULT_STALE_AFTER_DAYS = 30


class LegalEntity(TenantMixin, db.Model):
    """One legal entity of an organisation (ECB-30): e.g. a UK Ltd and a Nigerian Ltd."""

    __tablename__ = "company_legal_entities"

    id = db.Column(db.Integer, primary_key=True)
    legal_name = db.Column(db.String(255), nullable=False)
    jurisdiction = db.Column(db.String(64), nullable=True)
    registration_number = db.Column(db.String(64), nullable=True)
    stale_after_days = db.Column(db.Integer, nullable=False, default=DEFAULT_STALE_AFTER_DAYS)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    facts = db.relationship(
        "ProfileFact", back_populates="legal_entity", cascade="all, delete-orphan", lazy="select"
    )
    insurance_covers = db.relationship(
        "InsuranceCover", back_populates="legal_entity", cascade="all, delete-orphan", lazy="select"
    )


class ProfileFact(TenantMixin, db.Model):
    """One profile field of one legal entity, with visibility and provenance (ECB-01/04/05)."""

    __tablename__ = "company_profile_facts"
    __table_args__ = (
        db.Index("ix_company_profile_facts_entity_key", "legal_entity_id", "key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    legal_entity_id = db.Column(
        db.Integer, db.ForeignKey("company_legal_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group = db.Column(db.String(32), nullable=False)
    key = db.Column(db.String(64), nullable=False)
    # Set when the value is personal data about one person (director, connected person).
    person_ref = db.Column(db.String(128), nullable=True)
    value = db.Column(db.Text, nullable=True)
    visibility = db.Column(db.String(16), nullable=False, default=VISIBILITY_PRIVATE, server_default=VISIBILITY_PRIVATE)
    source = db.Column(db.Text, nullable=True)
    confirmed_at = db.Column(db.DateTime, nullable=True)
    confirmed_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    legal_entity = db.relationship("LegalEntity", back_populates="facts")


class InsuranceCover(TenantMixin, db.Model):
    """A dated insurance cover entry (ECB-02)."""

    __tablename__ = "company_insurance_covers"

    id = db.Column(db.Integer, primary_key=True)
    legal_entity_id = db.Column(
        db.Integer, db.ForeignKey("company_legal_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cover_type = db.Column(db.String(64), nullable=False)
    insurer = db.Column(db.String(255), nullable=False)
    policy_number = db.Column(db.String(128), nullable=True)
    indemnity_limit = db.Column(db.Numeric(14, 2), nullable=True)
    currency = db.Column(db.String(3), nullable=False, default="GBP", server_default="GBP")
    start_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=True)
    certificate_ref = db.Column(db.String(512), nullable=True)
    visibility = db.Column(db.String(16), nullable=False, default=VISIBILITY_PRIVATE, server_default=VISIBILITY_PRIVATE)
    source = db.Column(db.Text, nullable=True)
    confirmed_at = db.Column(db.DateTime, nullable=True)
    confirmed_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    legal_entity = db.relationship("LegalEntity", back_populates="insurance_covers")


class ProfileAuditLog(TenantMixin, db.Model):
    """Append-only record of every profile change (ECB-20).

    Erasure (ECB-32) replaces personal values in ``old_value``/``new_value``
    with ``[redacted-erasure]`` but never deletes the row.
    """

    __tablename__ = "company_profile_audit_log"

    id = db.Column(db.Integer, primary_key=True)
    legal_entity_id = db.Column(
        db.Integer, db.ForeignKey("company_legal_entities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject_type = db.Column(db.String(32), nullable=False)
    subject_key = db.Column(db.String(128), nullable=False)
    action = db.Column(db.String(32), nullable=False)
    actor_kind = db.Column(db.String(16), nullable=False, default="user")
    actor_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    occurred_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    old_value = db.Column(db.Text, nullable=True)
    new_value = db.Column(db.Text, nullable=True)
    person_ref = db.Column(db.String(128), nullable=True, index=True)
    is_personal = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
