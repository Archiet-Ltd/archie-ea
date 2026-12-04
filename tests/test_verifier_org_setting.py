"""Tests for IFIOK_VERIFIER_ORG_ID configuration and verifier write-path guard.

These tests correspond to the specification rows S1–S12 in CW-6. They are marked
with @pytest.mark.verifier_org_setting and each restores the environment and
reloads config afterwards.
"""

from __future__ import annotations

import importlib
import os
import re
import sys
from contextlib import contextmanager
from typing import Generator

import pytest
from click.testing import CliRunner
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import text
from werkzeug.routing import Rule

# Ensure the app package is importable when tests run from the tests/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from app.models.archimate_core import ArchiMateElement
from app.models.verifier_api_key import VerifierApiKey
from app.models.organization import Organization
from app.extensions import db

pytestmark = pytest.mark.verifier_org_setting


# ---------------------------------------------------------------------------
# Context manager for isolated config reloads (satisfies S12)
# ---------------------------------------------------------------------------
@contextmanager
def config_env(env_vars: dict[str, str | None]) -> Generator[type[config.Config], None, None]:
    """Temporarily set environment variables, reload config, and restore afterwards.

    After the context exits, the original environment is restored, config is
    reloaded, and the Config.IFIOK_VERIFIER_ORG_ID is asserted to equal its
    value before the context was entered.
    """
    original_env = {k: os.environ.get(k) for k in env_vars}
    original_value = config.Config.IFIOK_VERIFIER_ORG_ID
    try:
        for k, v in env_vars.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        importlib.reload(config)
        yield config.Config
    finally:
        for k, v in original_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        importlib.reload(config)
        assert config.Config.IFIOK_VERIFIER_ORG_ID == original_value


# ---------------------------------------------------------------------------
# S1–S3: Config loading from environment
# ---------------------------------------------------------------------------
def test_S1_env_set_to_valid_int() -> None:
    """S1: IFIOK_VERIFIER_ORG_ID="123" -> Config.IFIOK_VERIFIER_ORG_ID == 123 (int)."""
    with config_env({"IFIOK_VERIFIER_ORG_ID": "123"}) as Config:
        assert Config.IFIOK_VERIFIER_ORG_ID == 123
        assert isinstance(Config.IFIOK_VERIFIER_ORG_ID, int)


def test_S2_env_absent() -> None:
    """S2: environment variable absent -> Config.IFIOK_VERIFIER_ORG_ID is None."""
    with config_env({"IFIOK_VERIFIER_ORG_ID": None}) as Config:
        assert Config.IFIOK_VERIFIER_ORG_ID is None


def test_S3_env_set_to_non_int() -> None:
    """S3: environment value "abc" -> Config.IFIOK_VERIFIER_ORG_ID is None."""
    with config_env({"IFIOK_VERIFIER_ORG_ID": "abc"}) as Config:
        assert Config.IFIOK_VERIFIER_ORG_ID is None


# ---------------------------------------------------------------------------
# S8: Invalid environment values (parametrised) all yield None
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "invalid_value",
    [
        "",
        "   ",
        " 123 ",
        "0",
        "-1",
        "1e3",
        "+5",
        "012",
        "12.0",
    ],
)
def test_S8_env_invalid_values_yield_none(invalid_value: str) -> None:
    """S8: each invalid raw value -> Config.IFIOK_VERIFIER_ORG_ID is None."""
    with config_env({"IFIOK_VERIFIER_ORG_ID": invalid_value}) as Config:
        assert Config.IFIOK_VERIFIER_ORG_ID is None


# ---------------------------------------------------------------------------
# Helpers for HTTP route tests
# ---------------------------------------------------------------------------
def _issue_verifier_key(db_session, org_id: int, label: str = "test-verifier", scopes: str = "verifier:write") -> tuple[VerifierApiKey, str]:
    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes=scopes)
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth_header(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


# ---------------------------------------------------------------------------
# S4–S5: HTTP route behaviour when verifier org is not configured / matches
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# S9: All verifier routes return 403 "not configured" when org is None
# ---------------------------------------------------------------------------
def test_S9_verifier_routes_return_403_not_configured(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S9: each keyed verifier route -> 403 with "not configured" when org is None.
    
    Routes whose path contains /work-packages require a key with scope builder:claim;
    all other routes require verifier:write. Issue two keys for the same organisation
    (one per scope) and call each route with the key whose scope it requires.
    """
    org = make_org("Verifier Org")
    original = app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        app.config["IFIOK_VERIFIER_ORG_ID"] = None

        # Issue two keys for the same organisation, one per required scope
        _, secret_verifier = _issue_verifier_key(db_session, org.id, label="test-verifier-write", scopes="verifier:write")
        _, secret_builder = _issue_verifier_key(db_session, org.id, label="test-builder-claim", scopes="builder:claim")

        headers_verifier = _auth_header(secret_verifier)
        headers_builder = _auth_header(secret_builder)

        # Collect all verifier routes and methods (excluding HEAD, OPTIONS)
        checked = 0
        failures = []
        for rule in app.url_map.iter_rules():
            if not rule.rule.startswith("/api/v1/verifier"):
                continue
            # Replace any <int:...> converter argument with 1
            url = rule.rule
            for arg in rule.arguments:
                url = re.sub(rf"<int:{arg}>", "1", url)
            
            # Determine which key to use based on path
            # Routes containing /work-packages require builder:claim
            use_builder_scope = "/work-packages" in rule.rule
            headers = headers_builder if use_builder_scope else headers_verifier
            
            for method in rule.methods:
                if method in ("HEAD", "OPTIONS"):
                    continue
                if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                    continue
                checked += 1
                response = client.open(method=method, path=url, json={}, headers=headers)
                if response.status_code != 403:
                    failures.append((method, url, response.status_code, response.get_json()))
                    continue
                data = response.get_json()
                if "not configured" not in data.get("message", "").lower():
                    failures.append((method, url, response.status_code, data))

        # Assert at least 5 route-method pairs were checked
        assert checked >= 5, f"Expected at least 5 route-method pairs, checked {checked}"
        # Assert no failures
        assert not failures, f"Routes not returning 403 with 'not configured': {failures}"
    finally:
        if original is None:
            app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            app.config["IFIOK_VERIFIER_ORG_ID"] = original


# ---------------------------------------------------------------------------
# S10: GET /api/v1/verifier/gaps returns 403 with "not configured" (replaces S6)
# ---------------------------------------------------------------------------
def test_S10_verifier_org_none_get_gaps_returns_403_with_message(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S10: app.config value = None -> GET /api/v1/verifier/gaps returns 403 and message contains "not configured"."""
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
        data = response.get_json()
        assert "not configured" in data.get("message", "").lower()
    finally:
        if original is None:
            app.config.pop("IFIOK_VERIFIER_ORG_ID", None)
        else:
            app.config["IFIOK_VERIFIER_ORG_ID"] = original


# ---------------------------------------------------------------------------
# S11: Wrong organisation id -> 403 without "not configured"
# ---------------------------------------------------------------------------
def test_S11_verifier_org_mismatch_returns_403_without_not_configured(
    app: Flask, client: FlaskClient, db_session, make_org
) -> None:
    """S11: app.config = another org's id; key from first org -> 403, message does NOT contain "not configured"."""
    org1 = make_org("Verifier Org 1")
    org2 = make_org("Verifier Org 2")
    original = app.config.get("IFIOK_VERIFIER_ORG_ID")
    try:
        app.config["IFIOK_VERIFIER_ORG_ID"] = org2.id

        _, secret = _issue_verifier_key(db_session, org1.id)

        response = client.post(
            "/api/v1/verifier/requirements",
            json={"name": "Test Requirement"},
            headers=_auth_header(secret),
        )

        assert response.status_code == 403
        data = response.get_json()
        assert "not configured" not in data.get("message", "").lower()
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
