"""Company profile module (Entelim Company Brain, Slice 1).

Self-contained module exposing ``register(app)`` for
``app/_bootstrap/blueprints.py``.
"""

from .routes import company_profile_bp


def register(app):
    """Register the company-profile blueprint on *app* (idempotent)."""
    if company_profile_bp.name in app.blueprints:
        return
    app.register_blueprint(company_profile_bp)


__all__ = ["register", "company_profile_bp"]
