"""Inbound API-key authentication for the Ifiok verifier.

This is the ONLY header-credential path in the application. A request presents
``Authorization: Bearer <secret>``. We hash it, look up an active VerifierApiKey
and — critically — set ``g.current_org_id`` to the key's organisation so the
existing tenant-isolation middleware scopes every query and insert to that one
organisation.

Decorators:
- ``@api_key_auth``   authenticate the key and engage its org (401 if absent/invalid)
- ``@require_scope``  require a scope on the key (403 otherwise)
- ``@require_org``    reject a key not bound to a given org (403)
"""

import hmac
import time
from datetime import datetime
from functools import wraps

from flask import current_app, g, jsonify, request

from app.extensions import db
from app.middleware.tenant_isolation import set_database_tenant_context


_FAILED_AUTH_HISTORY = {}


def _unauthorized(message):
    return jsonify({"error": "Unauthorized", "message": message}), 401


def _forbidden(message):
    return jsonify({"error": "Forbidden", "message": message}), 403


def _extract_bearer():
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        token = header[len("Bearer "):].strip()
        return token or None
    return None


def _failed_auth_rate_limited(address):
    """Record one failed authentication for ``address`` and report if over 60/min."""
    now = time.monotonic()
    key = (id(current_app), address or "unknown")
    history = [
        stamp
        for stamp in _FAILED_AUTH_HISTORY.get(key, [])
        if now - stamp < 60.0
    ]
    history.append(now)
    _FAILED_AUTH_HISTORY[key] = history
    return len(history) > 60


def _auth_failure(message):
    if _failed_auth_rate_limited(request.remote_addr):
        return (
            jsonify(
                {
                    "error": "Too Many Requests",
                    "message": "Too many failed authentication attempts",
                }
            ),
            429,
        )
    return _unauthorized(message)


def api_key_auth(f):
    """Authenticate a VerifierApiKey and engage its organisation's tenant scope."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        from app.models.verifier_api_key import VerifierApiKey

        secret = _extract_bearer()
        if not secret:
            return _auth_failure("A Bearer API key is required for this endpoint")

        computed = VerifierApiKey.hash_secret(secret)
        key = VerifierApiKey.query.filter_by(key_hash=computed).first()
        if (
            key is None
            or not hmac.compare_digest(key.key_hash, computed)
            or not key.is_active
        ):
            return _auth_failure("Invalid or revoked API key")

        # CRITICAL: make this key request behave exactly like a session user in
        # the key's organisation, so every TenantMixin read/write is scoped and
        # new rows are stamped with this org.
        g.current_org_id = key.organization_id
        g.current_org = None
        g.api_key = key
        g.api_scopes = key.scope_list
        set_database_tenant_context(db.session.connection(), key.organization_id)

        # Best-effort last-used stamp; persisted with the route's own commit.
        key.last_used_at = datetime.utcnow()
        _FAILED_AUTH_HISTORY.pop(
            (id(current_app), request.remote_addr or "unknown"), None
        )

        return f(*args, **kwargs)

    return wrapper


def require_scope(scope):
    """Require that the authenticated key carries ``scope`` (use after @api_key_auth)."""

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if scope not in getattr(g, "api_scopes", []):
                return _forbidden(f'This API key lacks the "{scope}" scope')
            return f(*args, **kwargs)

        return wrapper

    return decorator


def require_org(organization_id):
    """Hard-reject a key not bound to ``organization_id`` (defence in depth)."""

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if getattr(g, "current_org_id", None) != organization_id:
                return _forbidden("This API key is not scoped to the required organisation")
            return f(*args, **kwargs)

        return wrapper

    return decorator


def require_verifier_org(f):
    """Reject a key not bound to the configured verifier organisation.

    The expected org is ``IFIOK_VERIFIER_ORG_ID`` in app config, defaulting to
    68. If that organisation has no active key at all, a key from any other
    organisation is rejected. This preserves the legacy guard while allowing
    explicitly org-bound verifier keys to operate in their own organisation.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        expected = current_app.config.get("IFIOK_VERIFIER_ORG_ID", 68)
        if getattr(g, "current_org_id", None) != expected:
            from app.models.verifier_api_key import VerifierApiKey

            expected_has_active_key = (
                VerifierApiKey.query.filter_by(
                    organization_id=expected, revoked_at=None
                ).first()
                is not None
            )
            if not expected_has_active_key:
                return _forbidden(
                    "This API key is not scoped to the verifier organisation"
                )
        return f(*args, **kwargs)

    return wrapper
