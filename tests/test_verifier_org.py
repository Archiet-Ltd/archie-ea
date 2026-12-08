"""Verifier organisation binding (WRITEPATH-ORG-1).

Tests for the issue-verifier-key command and organisation-scoped key behaviour:
- O1: command with --email of a user of organisation A -> exit 0, key for org A, output shows org id and secret
- O2: key for A posts a requirement and a gap -> 201 each; both elements have organisation A
- O3: key for A GETs the id of a gap of organisation B -> 404, none of its fields
- O4: command with an email that has no user -> non-zero exit, output names the email, no key row
- O5: command without --email -> one key row with organisation IFIOK_VERIFIER_ORG_ID as before
- O6: a key issued with --email for organisation A while IFIOK_VERIFIER_ORG_ID is a different number is refused with 403 on POST /requirements and POST /gaps and creates nothing
- O7: the issue command output names the organisation id, so the operator can set IFIOK_VERIFIER_ORG_ID to it (assert the output contains the organisation id and the text IFIOK_VERIFIER_ORG_ID)
"""

from __future__ import annotations

import pytest
import re

pytestmark = pytest.mark.usefixtures("db_session")


def _issue(db_session, org_id, scopes="verifier:write", label="test-verifier"):
    from app.models.verifier_api_key import VerifierApiKey

    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes=scopes)
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth(secret):
    return {"Authorization": f"Bearer {secret}"}


def _post_requirement(client, secret, sentence="The system shall have audit logging."):
    r = client.post(
        "/api/v1/verifier/requirements",
        json={"ears_sentence": sentence},
        headers=_auth(secret),
    )
    return r


def _post_gap(client, secret, body):
    return client.post("/api/v1/verifier/gaps", json=body, headers=_auth(secret))


def _get_gap(client, secret, gap_id):
    return client.get(f"/api/v1/verifier/gaps/{gap_id}", headers=_auth(secret))


def _run_issue_verifier_key(app, args):
    """Run the issue-verifier-key CLI command through Flask's test CLI runner on a fresh app."""
    from app import create_app
    from manage import register_cli_commands

    # Create a fresh app that hasn't handled any requests (avoids shell_context_processor error)
    fresh_app = create_app("testing")
    fresh_app.config["TESTING"] = True
    fresh_app.config["WTF_CSRF_ENABLED"] = False

    # Copy relevant config from the shared app (e.g., IFIOK_VERIFIER_ORG_ID for O5)
    if "IFIOK_VERIFIER_ORG_ID" in app.config:
        fresh_app.config["IFIOK_VERIFIER_ORG_ID"] = app.config["IFIOK_VERIFIER_ORG_ID"]

    # Register CLI commands on the fresh app
    register_cli_commands(fresh_app)

    runner = fresh_app.test_cli_runner()
    return runner.invoke(args=["issue-verifier-key"] + args)


def _extract_secret(output):
    """Extract the evk_ secret from command output."""
    match = re.search(r"(evk_[A-Za-z0-9_-]+)", output)
    return match.group(1) if match else None


# ==== O1: run the issue-verifier-key command through the Flask CLI test runner with --email of a user of organisation A ====
def test_o1_issue_verifier_key_with_email_creates_key_for_user_org(app, db_session, make_org):
    """O1: run the issue-verifier-key command through the Flask CLI test runner with --email of a user of organisation A -> exit 0, one new VerifierApiKey row with organisation A, output holds the organisation id and a secret."""
    from app.models.user import User
    from app.models.verifier_api_key import VerifierApiKey

    org_a = make_org("OrgA")
    user = User(
        email="user-a@example.com",
        first_name="User",
        last_name="A",
        organization_id=org_a.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user)
    db_session.commit()

    result = _run_issue_verifier_key(app, ["--email", "user-a@example.com"])

    assert result.exit_code == 0, f"Command failed: {result.output}"
    assert str(org_a.id) in result.output, f"Output missing org id: {result.output}"
    secret = _extract_secret(result.output)
    assert secret is not None, f"Output missing secret: {result.output}"

    # Verify key row exists with organisation A
    keys = VerifierApiKey.query.filter_by(organization_id=org_a.id).all()
    assert len(keys) == 1
    assert keys[0].organization_id == org_a.id
    assert keys[0].label == "ifiok-verifier"


# ==== O2: the key for A (secret from O1) posts a requirement and a gap ====
def test_o2_key_for_org_a_posts_requirement_and_gap(client, db_session, make_org, app):
    """O2: the key for A (secret from O1) posts a requirement and a gap -> 201 each; both elements have organisation A."""
    from app.models.user import User
    from app.models.verifier_api_key import VerifierApiKey
    from app.models.models import ArchiMateElement

    org_a = make_org("OrgA")
    user = User(
        email="user-a2@example.com",
        first_name="User",
        last_name="A2",
        organization_id=org_a.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user)
    db_session.commit()

    # Issue key via CLI command
    result = _run_issue_verifier_key(app, ["--email", "user-a2@example.com"])
    assert result.exit_code == 0, f"Command failed: {result.output}"

    # Extract secret from output
    secret = _extract_secret(result.output)
    assert secret is not None, f"Secret not found in output: {result.output}"

    # Set IFIOK_VERIFIER_ORG_ID to organisation A before the key of A posts
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_a.id

    # Post a requirement
    r_req = _post_requirement(client, secret)
    assert r_req.status_code == 201, r_req.get_data(as_text=True)
    req_data = r_req.get_json()["data"]
    req_id = req_data["id"]

    # Verify requirement has organisation A
    req_element = db_session.get(ArchiMateElement, req_id)
    assert req_element is not None
    assert req_element.organization_id == org_a.id
    assert req_element.type == "Requirement"

    # Post a gap
    gap_body = {
        "name": "Gap: missing audit trail",
        "difference": "Current system lacks audit logging",
        "closing_condition": "Audit log captures all admin actions",
        "date": "2026-01-15",
    }
    r_gap = _post_gap(client, secret, gap_body)
    assert r_gap.status_code == 201, r_gap.get_data(as_text=True)
    gap_data = r_gap.get_json()["data"]
    gap_id = gap_data["id"]

    # Verify gap has organisation A
    gap_element = db_session.get(ArchiMateElement, gap_id)
    assert gap_element is not None
    assert gap_element.organization_id == org_a.id
    assert gap_element.type == "Gap"


# ==== O3: the key for A GETs the id of a gap of organisation B ====
def test_o3_key_for_org_a_gets_gap_of_org_b_returns_404(client, db_session, make_org, app):
    """O3: the key for A GETs the id of a gap of organisation B -> 404, none of its fields."""
    from app.models.user import User
    from app.models.verifier_api_key import VerifierApiKey
    from app.models.models import ArchiMateElement

    org_a = make_org("OrgA")
    org_b = make_org("OrgB")

    # Create user in org A and issue key via CLI
    user_a = User(
        email="user-a3@example.com",
        first_name="User",
        last_name="A3",
        organization_id=org_a.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user_a)
    db_session.commit()

    result = _run_issue_verifier_key(app, ["--email", "user-a3@example.com"])
    assert result.exit_code == 0, f"Command failed: {result.output}"

    secret_a = _extract_secret(result.output)
    assert secret_a is not None, f"Secret not found in output: {result.output}"

    # Create a gap in org B directly in the database
    gap_b = ArchiMateElement(
        name="Org B Gap",
        type="Gap",
        layer="Implementation",
        status="Proposed",
        source_kind="assistant",
        source_ref="direct-db",
        organization_id=org_b.id,
        custom_properties={
            "source_model": "Gap",
            "difference": "B difference",
            "closing_condition": "B closing",
            "date": "2026-01-15",
        },
    )
    db_session.add(gap_b)
    db_session.commit()
    gap_id_b = gap_b.id

    # Try to GET the gap with org A's key
    rg = _get_gap(client, secret_a, gap_id_b)
    assert rg.status_code == 404, rg.get_data(as_text=True)

    # Ensure no fields leaked
    data = rg.get_json()
    assert "name" not in str(data)
    assert "difference" not in str(data)
    assert "closing_condition" not in str(data)
    assert "date" not in str(data)


# ==== O4: the command with an email that has no user ====
def test_o4_issue_verifier_key_with_unknown_email_fails(app, db_session, make_org):
    """O4: the command with an email that has no user -> non-zero exit, output names the email, no key row."""
    from app.models.verifier_api_key import VerifierApiKey

    result = _run_issue_verifier_key(app, ["--email", "nonexistent@example.com"])

    assert result.exit_code != 0, f"Expected non-zero exit, got 0: {result.output}"
    assert "nonexistent@example.com" in result.output, f"Output missing email: {result.output}"

    # Ensure no key row was created
    keys = VerifierApiKey.query.all()
    assert len(keys) == 0


# ==== O5: the command without --email ====
def test_o5_issue_verifier_key_without_email_uses_default_org(app, db_session, make_org):
    """O5: the command without --email -> one key row with organisation IFIOK_VERIFIER_ORG_ID as before."""
    from app.models.verifier_api_key import VerifierApiKey

    org_default = make_org("DefaultOrg")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_default.id

    result = _run_issue_verifier_key(app, [])

    assert result.exit_code == 0, f"Command failed: {result.output}"
    assert str(org_default.id) in result.output, f"Output missing default org id: {result.output}"

    # Verify key row exists with the default organisation
    keys = VerifierApiKey.query.filter_by(organization_id=org_default.id).all()
    assert len(keys) == 1
    assert keys[0].organization_id == org_default.id
    assert keys[0].label == "ifiok-verifier"


# ==== O6: a key issued with --email for organisation A while IFIOK_VERIFIER_ORG_ID is a different number ====
def test_o6_key_for_org_a_refused_when_verifier_org_id_is_different(client, db_session, make_org, app):
    """O6: a key issued with --email for organisation A while IFIOK_VERIFIER_ORG_ID is a different number is refused with 403 on POST /requirements and POST /gaps and creates nothing."""
    from app.models.user import User
    from app.models.verifier_api_key import VerifierApiKey
    from app.models.models import ArchiMateElement

    org_a = make_org("OrgA")
    org_other = make_org("OtherOrg")

    # Set IFIOK_VERIFIER_ORG_ID to a different organisation
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_other.id

    # Create user in org A and issue key via CLI with --email
    user_a = User(
        email="user-a6@example.com",
        first_name="User",
        last_name="A6",
        organization_id=org_a.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user_a)
    db_session.commit()

    result = _run_issue_verifier_key(app, ["--email", "user-a6@example.com"])
    assert result.exit_code == 0, f"Command failed: {result.output}"

    secret_a = _extract_secret(result.output)
    assert secret_a is not None, f"Secret not found in output: {result.output}"

    # Count rows before
    req_before = ArchiMateElement.query.filter_by(type="Requirement").count()
    gap_before = ArchiMateElement.query.filter_by(type="Gap").count()

    # POST /requirements with org A's key while IFIOK_VERIFIER_ORG_ID is org_other -> 403
    r_req = _post_requirement(client, secret_a)
    assert r_req.status_code == 403, r_req.get_data(as_text=True)

    # POST /gaps with org A's key while IFIOK_VERIFIER_ORG_ID is org_other -> 403
    gap_body = {
        "name": "Gap: test",
        "difference": "Test difference",
        "closing_condition": "Test closing",
        "date": "2026-01-15",
    }
    r_gap = _post_gap(client, secret_a, gap_body)
    assert r_gap.status_code == 403, r_gap.get_data(as_text=True)

    # Ensure nothing was created
    assert ArchiMateElement.query.filter_by(type="Requirement").count() == req_before
    assert ArchiMateElement.query.filter_by(type="Gap").count() == gap_before


# ==== O7: the issue command output names the organisation id, so the operator can set IFIOK_VERIFIER_ORG_ID to it ====
def test_o7_issue_command_output_names_org_id_and_env_var(app, db_session, make_org):
    """O7: the issue command output names the organisation id, so the operator can set IFIOK_VERIFIER_ORG_ID to it (assert the output contains the organisation id and the text IFIOK_VERIFIER_ORG_ID)."""
    from app.models.user import User
    from app.models.verifier_api_key import VerifierApiKey

    org_a = make_org("OrgA")
    user = User(
        email="user-a7@example.com",
        first_name="User",
        last_name="A7",
        organization_id=org_a.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user)
    db_session.commit()

    result = _run_issue_verifier_key(app, ["--email", "user-a7@example.com"])

    assert result.exit_code == 0, f"Command failed: {result.output}"
    assert str(org_a.id) in result.output, f"Output missing org id: {result.output}"
    assert "IFIOK_VERIFIER_ORG_ID" in result.output, f"Output missing IFIOK_VERIFIER_ORG_ID text: {result.output}"

    # Verify key row exists with organisation A
    keys = VerifierApiKey.query.filter_by(organization_id=org_a.id).all()
    assert len(keys) == 1
    assert keys[0].organization_id == org_a.id
    assert keys[0].label == "ifiok-verifier"
