"""Tests for MCP write tools: record_requirement and record_gap.

These tests follow the same patterns as the existing MCP tests in
app/modules/mcp/tests/ — they use the shared fixtures from tests/conftest.py,
mint tokens with specific scopes via _mint_token_with_scope, and call tools
through the JSON-RPC endpoint using a fresh, cookie-less test client.
"""

from __future__ import annotations

import json

from app.modules.mcp.tests.test_scope_enforcement import (
    _mint_token_with_scope,
    _clear_cached_identity,
)
from app.modules.mcp.tests.test_tools import _make_user, _mcp_tools_list
from app.modules.oauth_provider.scopes import MCP_READ_SCOPE


# The new write scope constant that should exist alongside MCP_READ_SCOPE
MCP_WRITE_SCOPE = "mcp:write"


def _mcp_call_raw(client, token: str, method: str, params: dict) -> tuple[int, dict]:
    """Low-level MCP call returning status and body, for tests that need to inspect non-200 responses."""
    _clear_cached_identity()
    bearer_client = client.application.test_client()
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    resp = bearer_client.post(
        "/mcp",
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp.status_code, resp.get_json()


class TestMCPWriteToolsListed:
    """T1: tools/list with mcp:write token includes record_requirement and record_gap."""

    def test_tools_list_includes_write_tools(self, client, db_session, make_org):
        from flask import current_app

        org = make_org("mcp-write-list")
        user = _make_user(db_session, org, "mcp-write-list@example.com")

        # Token with both read and write scopes
        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        tools = _mcp_tools_list(client, token)
        tool_names = {t["name"] for t in tools}

        assert "record_requirement" in tool_names, f"record_requirement not in {tool_names}"
        assert "record_gap" in tool_names, f"record_gap not in {tool_names}"

        # Verify they have the expected annotations (readOnlyHint: false for write tools)
        for tool in tools:
            if tool["name"] in ("record_requirement", "record_gap"):
                assert tool["annotations"].get("readOnlyHint") is False, \
                    f"{tool['name']} should have readOnlyHint: false"


class TestRecordRequirement:
    """T2: record_requirement with a sentence creates a Proposed Requirement and returns its element id."""

    def test_record_requirement_creates_proposed_requirement(self, client, db_session, make_org):
        from flask import current_app
        from app.models.archimate_core import ArchiMateElement

        org = make_org("mcp-write-req")
        user = _make_user(db_session, org, "mcp-write-req@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        sentence = "The system SHALL provide a REST API for requirement management."
        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_requirement",
            "arguments": {"sentence": sentence},
        })

        assert status == 200, body
        assert "error" not in body, body

        result = json.loads(body["result"]["content"][0]["text"])
        assert result["success"] is True, result
        assert "element_id" in result, result
        element_id = result["element_id"]
        assert isinstance(element_id, int) and element_id > 0

        # Verify the element exists in the database with correct properties
        element = db_session.get(ArchiMateElement, element_id)
        assert element is not None, "Requirement element not found in database"
        assert element.type == "Requirement"
        assert element.layer == "Motivation"
        assert element.status == "Proposed"
        assert element.organization_id == org.id
        assert sentence in (element.description or "")
        assert element.source_kind == "assistant"


class TestRecordGap:
    """T3a/T3b: record_gap creates a Proposed Gap with all required fields; missing closing_condition returns error."""

    def test_record_gap_creates_proposed_gap(self, client, db_session, make_org):
        from flask import current_app
        from app.models.archimate_core import ArchiMateElement

        org = make_org("mcp-write-gap")
        user = _make_user(db_session, org, "mcp-write-gap@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_gap",
            "arguments": {
                "name": "Missing API authentication",
                "difference": "Current API lacks OAuth2 authentication",
                "closing_condition": "OAuth2 authentication implemented and verified",
                "date": "2026-12-01",
            },
        })

        assert status == 200, body
        assert "error" not in body, body

        result = json.loads(body["result"]["content"][0]["text"])
        assert result["success"] is True, result
        assert "element_id" in result, result
        element_id = result["element_id"]
        assert isinstance(element_id, int) and element_id > 0

        # Verify the element exists in the database with correct properties
        element = db_session.get(ArchiMateElement, element_id)
        assert element is not None, "Gap element not found in database"
        assert element.type == "Gap"
        assert element.layer == "Implementation"
        assert element.status == "Proposed"
        assert element.organization_id == org.id
        props = element.custom_properties or {}
        assert props.get("difference") == "Current API lacks OAuth2 authentication"
        assert props.get("closing_condition") == "OAuth2 authentication implemented and verified"
        assert props.get("date") == "2026-12-01"
        assert props.get("source_model") == "Gap"
        assert element.source_kind == "assistant"

    def test_record_gap_without_closing_condition_returns_error(self, client, db_session, make_org):
        from flask import current_app
        from app.models.archimate_core import ArchiMateElement

        org = make_org("mcp-write-gap-no-close")
        user = _make_user(db_session, org, "mcp-write-gap-no-close@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_gap",
            "arguments": {
                "name": "Incomplete gap",
                "difference": "Something is missing",
                "date": "2026-12-01",
                # closing_condition deliberately omitted
            },
        })

        # Should return an error response (not 200)
        assert status != 200, f"Expected error status, got {status}: {body}"
        assert "error" in body, body
        error_msg = body["error"]["message"].lower()
        assert "closing_condition" in error_msg, f"Error should mention closing_condition: {body}"

        # Verify no Gap element was created
        gaps = ArchiMateElement.query.filter_by(
            type="Gap", organization_id=org.id
        ).all()
        assert len(gaps) == 0, f"Gap should not have been created: {gaps}"


class TestScopeEnforcement:
    """T4: token with only mcp:read gets insufficient_scope on write tools."""

    def test_read_only_token_refused_on_record_requirement(self, client, db_session, make_org):
        from flask import current_app

        org = make_org("mcp-write-scope-req")
        user = _make_user(db_session, org, "mcp-write-scope-req@example.com")

        # Token with ONLY mcp:read
        token = _mint_token_with_scope(current_app, user, org, scope=MCP_READ_SCOPE)

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_requirement",
            "arguments": {"sentence": "Test requirement"},
        })

        assert status == 403, f"Expected 403, got {status}: {body}"
        assert "error" in body, body
        assert "insufficient_scope" in body["error"]["message"], body
        assert MCP_WRITE_SCOPE in body["error"]["message"], body

    def test_read_only_token_refused_on_record_gap(self, client, db_session, make_org):
        from flask import current_app

        org = make_org("mcp-write-scope-gap")
        user = _make_user(db_session, org, "mcp-write-scope-gap@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=MCP_READ_SCOPE)

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_gap",
            "arguments": {
                "name": "Test gap",
                "difference": "Test difference",
                "closing_condition": "Test condition",
                "date": "2026-12-01",
            },
        })

        assert status == 403, f"Expected 403, got {status}: {body}"
        assert "error" in body, body
        assert "insufficient_scope" in body["error"]["message"], body
        assert MCP_WRITE_SCOPE in body["error"]["message"], body


class TestCrossTenantIsolation:
    """T5: token of organisation A cannot access record created by organisation B."""

    def test_get_element_cross_tenant_returns_not_found(self, client, db_session, make_org):
        from flask import current_app
        from app.models.archimate_core import ArchiMateElement

        org_a = make_org("mcp-write-iso-a")
        org_b = make_org("mcp-write-iso-b")

        user_a = _make_user(db_session, org_a, "mcp-write-iso-a@example.com")
        user_b = _make_user(db_session, org_b, "mcp-write-iso-b@example.com")

        # User B creates a requirement via the write tool
        token_b = _mint_token_with_scope(current_app, user_b, org_b, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")
        status, body = _mcp_call_raw(client, token_b, "tools/call", {
            "name": "record_requirement",
            "arguments": {"sentence": "Org B's requirement"},
        })
        assert status == 200, body
        result_b = json.loads(body["result"]["content"][0]["text"])
        element_id = result_b["element_id"]

        # Verify it exists for org B
        element = db_session.get(ArchiMateElement, element_id)
        assert element is not None
        assert element.organization_id == org_b.id

        # User A tries to get_element for org B's element
        token_a = _mint_token_with_scope(current_app, user_a, org_a, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")
        status, body = _mcp_call_raw(client, token_a, "tools/call", {
            "name": "get_element",
            "arguments": {"element_id": element_id},
        })

        # Should get a not-found style error (success: false, code: NOT_FOUND or similar)
        assert status == 200, body  # JSON-RPC returns 200 with error in result
        result = json.loads(body["result"]["content"][0]["text"])
        assert result["success"] is False, result
        assert "not found" in str(result).lower() or result.get("code") == "NOT_FOUND", result


class TestAuditLogging:
    """T6: successful write tool call creates an audit row like the read tools do."""

    def test_record_requirement_creates_audit_row(self, client, db_session, make_org):
        from flask import current_app
        from app.models.audit_log import AuditLog

        org = make_org("mcp-write-audit")
        user = _make_user(db_session, org, "mcp-write-audit@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_requirement",
            "arguments": {"sentence": "Audit test requirement"},
        })
        assert status == 200, body
        json.loads(body["result"]["content"][0]["text"])

        # Check audit log for mcp_tool_call with action success.
        # The audit row is written by _audit_tool_call in blueprint.py with:
        #   action="mcp_tool_call", table_name="mcp_tool", record_id=element_id,
        #   new_value={"status": "success", "tool": "record_requirement"}
        audit_rows = AuditLog.query.filter_by(
            action="mcp_tool_call",
            table_name="mcp_tool",
            organization_id=org.id,
            user_id=user.id,
        ).all()

        assert len(audit_rows) >= 1, "Expected at least one audit row for record_requirement"
        success_rows = [
            r for r in audit_rows
            if r.new_value and r.new_value.get("status") == "success" and r.new_value.get("tool") == "record_requirement"
        ]
        assert len(success_rows) >= 1, f"Expected success audit row for record_requirement, got: {[r.new_value for r in audit_rows]}"

    def test_record_gap_creates_audit_row(self, client, db_session, make_org):
        from flask import current_app
        from app.models.audit_log import AuditLog

        org = make_org("mcp-write-audit-gap")
        user = _make_user(db_session, org, "mcp-write-audit-gap@example.com")

        token = _mint_token_with_scope(current_app, user, org, scope=f"{MCP_READ_SCOPE} {MCP_WRITE_SCOPE}")

        status, body = _mcp_call_raw(client, token, "tools/call", {
            "name": "record_gap",
            "arguments": {
                "name": "Audit test gap",
                "difference": "Test difference",
                "closing_condition": "Test condition",
                "date": "2026-12-01",
            },
        })
        assert status == 200, body
        json.loads(body["result"]["content"][0]["text"])

        # Check audit log for mcp_tool_call with action success.
        # The audit row is written by _audit_tool_call in blueprint.py with:
        #   action="mcp_tool_call", table_name="mcp_tool", record_id=element_id,
        #   new_value={"status": "success", "tool": "record_gap"}
        audit_rows = AuditLog.query.filter_by(
            action="mcp_tool_call",
            table_name="mcp_tool",
            organization_id=org.id,
            user_id=user.id,
        ).all()

        assert len(audit_rows) >= 1, "Expected at least one audit row for record_gap"
        success_rows = [
            r for r in audit_rows
            if r.new_value and r.new_value.get("status") == "success" and r.new_value.get("tool") == "record_gap"
        ]
        assert len(success_rows) >= 1, f"Expected success audit row for record_gap, got: {[r.new_value for r in audit_rows]}"


class TestCSRFProtection:
    """T7: session-cookie call without CSRF header is refused, nothing created.

    The shared test suite runs with WTF_CSRF_ENABLED=False (tests/conftest.py).
    These tests temporarily enable CSRF to verify the protection works, following
    the same pattern as app/modules/mcp/tests/test_csrf.py's csrf_enabled fixture.
    """

    def _enable_csrf(self, app):
        """Context manager to temporarily enable CSRF."""
        original = app.config.get("WTF_CSRF_ENABLED")
        app.config["WTF_CSRF_ENABLED"] = True
        try:
            yield
        finally:
            app.config["WTF_CSRF_ENABLED"] = original

    def test_session_cookie_without_csrf_refused(self, client, db_session, make_org, login_as, app):
        from app.models.archimate_core import ArchiMateElement

        org = make_org("mcp-write-csrf")
        user = _make_user(db_session, org, "mcp-write-csrf@example.com")

        # Log in via session cookie
        login_as(client, user)

        # Call record_requirement via session cookie (no Authorization header, no CSRF token)
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "record_requirement",
                "arguments": {"sentence": "CSRF test requirement"},
            },
        }

        # Enable CSRF for this call; the session-cookie request must be rejected
        original_csrf = app.config.get("WTF_CSRF_ENABLED")
        app.config["WTF_CSRF_ENABLED"] = True
        try:
            resp = client.post("/mcp", data=json.dumps(payload), content_type="application/json")
        finally:
            app.config["WTF_CSRF_ENABLED"] = original_csrf

        # Should be rejected by CSRF (400 with error_type: csrf)
        assert resp.status_code == 400, f"Expected 400 CSRF, got {resp.status_code}: {resp.get_data(as_text=True)}"
        body = resp.get_json()
        assert body.get("error_type") == "csrf", body

        # Verify no element was created
        elements = ArchiMateElement.query.filter_by(
            type="Requirement", organization_id=org.id
        ).all()
        assert len(elements) == 0, f"Element should not have been created: {elements}"

    def test_session_cookie_without_csrf_refused_on_record_gap(self, client, db_session, make_org, login_as, app):
        from app.models.archimate_core import ArchiMateElement

        org = make_org("mcp-write-csrf-gap")
        user = _make_user(db_session, org, "mcp-write-csrf-gap@example.com")

        login_as(client, user)

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "record_gap",
                "arguments": {
                    "name": "CSRF test gap",
                    "difference": "Test difference",
                    "closing_condition": "Test condition",
                    "date": "2026-12-01",
                },
            },
        }

        # Enable CSRF for this call; the session-cookie request must be rejected
        original_csrf = app.config.get("WTF_CSRF_ENABLED")
        app.config["WTF_CSRF_ENABLED"] = True
        try:
            resp = client.post("/mcp", data=json.dumps(payload), content_type="application/json")
        finally:
            app.config["WTF_CSRF_ENABLED"] = original_csrf

        assert resp.status_code == 400, f"Expected 400 CSRF, got {resp.status_code}: {resp.get_data(as_text=True)}"
        body = resp.get_json()
        assert body.get("error_type") == "csrf", body

        gaps = ArchiMateElement.query.filter_by(
            type="Gap", organization_id=org.id
        ).all()
        assert len(gaps) == 0, f"Gap should not have been created: {gaps}"
