"""Tests for IFIOK_VERIFIER_ORG_ID configuration and verifier write-path guard.

These tests correspond to the specification rows S1–S7 in CW-6. They are marked
with @pytest.mark.verifier_org_setting and each restores the environment and
reloads config afterwards.
"""

from __future__ import annotations

import importlib
import os
import sys
from typing import Generator

import pytest
from click.testing import CliRunner
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import text

# Ensure the app package is importable when tests run from the tests/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from app.models.archimate_core import ArchiMateElement
from app.models.verifier_api_key import VerifierApiKey
from app.models.organization import Organization
from app.extensions import db

pytestmark = pytest.mark.verifier_org_setting


# ---------------------------------------------------------------------------
# Helpers for S1–S3: config module reload with isolated environment
# ---------------------------------------------------------------------------
def _reload_config_with_env(env_vars: dict[str, str | None]) -> type[config.Config]:
    """Reload config module with a temporary environment and return the Config class.

    The caller is responsible for restoring the original environment afterwards.
    """
    # Save original environment
    original_env = {k: os.environ.get(k) for k in env_vars}
    try:
        for k, v in env_vars.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        importlib.reload(config)
        return config.Config
    finally:
        # Restore original environment
        for k, v in original_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---------------------------------------------------------------------------
# S1–S3: Config loading from environment
# ---------------------------------------------------------------------------
def test_S1_env_set_to_valid_int(monkeypatch: pytest.MonkeyPatch) -> None:
    """S1: IFIOK_VERIFIER_ORG_ID="123" -> Config.IFIOK_VERIFIER_ORG_ID == 123 (int)."""
    Config = _reload_config_with_env({"IFIOK_VERIFIER_ORG_ID": "123"})
    assert Config.IFIOK_VERIFIER_ORG_ID == 123
    assert isinstance(Config.IFIOK_VERIFIER_ORG_ID, int)


def test_S2_env_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """S2: environment variable absent -> Config.IFIOK_VERIFIER_ORG_ID is None."""
    Config = _reload_config_with_env({"IFIOK_VERIFIER_ORG_ID": None})
    assert Config.IFIOK_VERIFIER_ORG_ID is None


def test_S3_env_set_to_non_int(monkeypatch: pytest.MonkeyPatch) -> None:
    """S3: environment value "abc" -> Config.IFIOK_VERIFIER_ORG_ID is None."""
    Config = _reload_config_with_env({"IFIOK_VERIFIER_ORG_ID": "abc"})
    assert Config.IFIOK_VERIFIER_ORG_ID is None


# ---------------------------------------------------------------------------
# S4–S6: HTTP route behaviour when verifier org is not configured
# ---------------------------------------------------------------------------
def _issue_verifier_key(db_session, org_id: int, label: str = "test-verifier") -> tuple[VerifierApiKey, str]:
    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes="verifier:write")
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth_header(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def test_S4_verifier_org_none_returns_403(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S4: app.config["IFIOK_VERIFIER_ORG_ID"] = None -> 403 with "not configured" message."""
    org = make_org("Verifier Org")
    original = app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        app.config["IFIOK_VERIFIER_ORG_ID"] = None

        _, secret = _issue_verifier_key(db_session, org.id)

        response = client.post(
            "/api/v1/verifier/requirements",
            json={"name": "Test Requirement"},
            headers=_auth_header(secret),
        )

        assert response.status_code == 403
        data = response.get_json()
        assert "not configured" in data.get("message", "").lower()

        # Ensure no element row was written (requirements are stored as ArchiMateElements)
        count = db_session.execute(
            text("SELECT count(*) FROM archimate_elements WHERE name = :n AND type = :t"),
            {"n": "Test Requirement", "t": "Requirement"},
        ).scalar()
        assert count == 0
    finally:
        if original is None:
            app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            app.config["IFIOK_VERIFIER_ORG_ID"] = original


def test_S5_verifier_org_matching_key_returns_201(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S5: app.config value = key's organisation id -> 201 (unchanged behaviour)."""
    org = make_org("Verifier Org")
    original = app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

        _, secret = _issue_verifier_key(db_session, org.id)

        response = client.post(
            "/api/v1/verifier/requirements",
            json={"name": "Test Requirement"},
            headers=_auth_header(secret),
        )

        assert response.status_code == 201
    finally:
        if original is None:
            app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            app.config["IFIOK_VERIFIER_ORG_ID"] = original


def test_S6_verifier_org_none_get_gaps_returns_403(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S6: app.config value = None -> GET /api/v1/verifier/gaps returns 403, never 200."""
    org = make_org("Verifier Org")
    original = app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        app.config["IFIOK_VERIFIER_ORG_ID"] = None

        _, secret = _issue_verifier_key(db_session, org.id)

        response = client.get(
            "/api/v1/verifier/gaps",
            headers=_auth_header(secret),
        )

        assert response.status_code == 403
        assert response.status_code != 200
    finally:
        if original is None:
            app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            app.config["IFIOK_VERIFIER_ORG_ID"] = original


# ---------------------------------------------------------------------------
# S7: CLI command issue-verifier-key refuses when not configured
# ---------------------------------------------------------------------------
def test_S7_cli_issue_verifier_key_refuses_when_not_configured(
    app: Flask, db_session
) -> None:
    """S7: app.config value = None -> CLI command exits non-zero with "not configured" message."""
    from manage import app as manage_app

    original = manage_app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        manage_app.config["IFIOK_VERIFIER_ORG_ID"] = None

        # Count rows before
        before = db_session.execute(text("SELECT count(*) FROM verifier_api_keys")).scalar()

        result = manage_app.test_cli_runner().invoke(args=["issue-verifier-key"])

        assert result.exit_code != 0
        assert "not configured" in result.output.lower()

        # Count rows after and assert equal
        after = db_session.execute(text("SELECT count(*) FROM verifier_api_keys")).scalar()
        assert after == before
    finally:
        if original is None:
            manage_app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            manage_app.config["IFIOK_VERIFIER_ORG_ID"] = original
