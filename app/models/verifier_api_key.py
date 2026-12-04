"""Verifier API key — the scoped inbound credential for the Ifiok verifier.

The plaintext secret is shown once at issue and never stored — only its SHA-256.
Keys are bound to one organisation, may expire, and may not mix verifier and
builder scopes.
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from app.extensions import db
from app.models.mixins.core import TimestampMixin


class VerifierApiKey(db.Model, TimestampMixin):
    __tablename__ = "verifier_api_keys"

    id = db.Column(db.Integer, primary_key=True)
    label = db.Column(db.String(120), nullable=False)

    # SHA-256 of the plaintext secret; the secret itself is never stored.
    key_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)

    # Space-separated scopes.
    scopes = db.Column(db.String(255), nullable=False, default="verifier:write")

    # Explicit org binding (not TenantMixin — see module docstring).
    organization_id = db.Column(
        db.Integer,
        db.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    revoked_at = db.Column(db.DateTime, nullable=True)
    last_used_at = db.Column(db.DateTime, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)

    @staticmethod
    def hash_secret(secret: str) -> str:
        return hashlib.sha256(secret.encode("utf-8")).hexdigest()

    @classmethod
    def issue(
        cls,
        organization_id: int,
        label: str,
        scopes: str = "verifier:write",
        expires_at=None,
    ):
        """Create a key bound to one organisation.

        Returns (model, plaintext_secret). The caller persists the model and must
        show the secret to a person exactly once, then discard it.
        """
        scope_list = (scopes or "verifier:write").split()
        has_verifier = any(scope.startswith("verifier:") for scope in scope_list)
        has_builder = "builder:claim" in scope_list
        if has_verifier and has_builder:
            raise ValueError(
                "A key cannot be issued with both verifier and builder scopes"
            )

        if expires_at is None:
            expires_at = datetime.utcnow() + timedelta(days=90)

        secret = "evk_" + secrets.token_urlsafe(40)
        key = cls(
            label=label,
            key_hash=cls.hash_secret(secret),
            scopes=scopes or "verifier:write",
            organization_id=organization_id,
            expires_at=expires_at,
        )
        return key, secret

    @property
    def scope_list(self):
        return (self.scopes or "").split()

    def has_scope(self, scope: str) -> bool:
        return scope in self.scope_list

    @property
    def is_active(self) -> bool:
        if self.revoked_at is not None:
            return False
        if self.expires_at is not None and self.expires_at <= datetime.utcnow():
            return False
        return True

    def __repr__(self):
        state = "active" if self.is_active else "revoked"
        return f"<VerifierApiKey {self.id} org={self.organization_id} {state}>"
