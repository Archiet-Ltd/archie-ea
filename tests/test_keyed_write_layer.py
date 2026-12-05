"""Keyed write layer parity (B-KEY-LAYER-1).

Verifies that the verifier write-path stores elements in the same layer
the interactive forms use, so gaps and requirements appear in the
architecture dashboard without manual repair.
"""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.usefixtures("db_session")


def _issue_verifier_key(db_session, org_id, label="test-verifier"):
    from app.models.verifier_api_key import VerifierApiKey

    key, secret = VerifierApiKey.issue(
        organization_id=org_id, label=label, scopes="verifier:write"
    )
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def _create_user(db_session, org, suffix, role_name="TestUser"):
    """Create a confirmed user in *org* with a minimal role."""
    from app.models import User, Role, Permission

    role = Role.query.filter_by(name=role_name).first()
    if role is None:
        # Permission(0) works for IntFlag enums; fall back to ADMINISTER if not.
        try:
            perms = Permission(0)
        except (ValueError, TypeError):
            perms = Permission.ADMINISTER
        role = Role(name=role_name, permissions=perms)
        db_session.add(role)
        db_session.flush()
    user = User(
        email=f"test-{suffix}-{uuid.uuid4().hex[:8]}@example.com",
        first_name="Test",
        last_name=suffix.capitalize(),
        organization_id=org.id,
        role=role,
        confirmed=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


# ----------------------------------------------------------------------
# Layer map used by the interactive forms (single source of truth)
# ----------------------------------------------------------------------
def _form_layer_map() -> dict[str, str]:
    """Return the element-type → layer mapping the form routes use."""
    from app.services.archimate_validity_service import _TYPE_LAYER, _normalize_type

    return {k: v for k, v in _TYPE_LAYER.items()}


# ----------------------------------------------------------------------
# L1  Gap written with a verifier key lands in the form layer
# ----------------------------------------------------------------------
def test_gap_layer_matches_form(client, db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue_verifier_key(db_session, org.id)

    gap_name = "Keyed-write gap"
    r = client.post(
        "/api/v1/verifier/gaps",
        json={"name": gap_name},
        headers=_auth(secret),
    )
    assert r.status_code == 201
    data = r.get_json()["data"]
    assert data["layer"] == _form_layer_map()["Gap"]

    # Verify persisted layer
    from app.models.archimate_core import ArchiMateElement

    stored = db_session.get(ArchiMateElement, data["id"])
    assert stored.layer == _form_layer_map()["Gap"]


# ----------------------------------------------------------------------
# L2  The new gap appears in the dashboard JSON list (layer=implementation, type=Gap)
# ----------------------------------------------------------------------
def test_gap_listed_in_dashboard_json(client, db_session, make_org, app, login_as):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue_verifier_key(db_session, org.id)

    gap_name = "Dashboard gap"
    client.post("/api/v1/verifier/gaps", json={"name": gap_name}, headers=_auth(secret))

    # A person in the same org views the dashboard JSON endpoint
    user = _create_user(db_session, org, "viewer")
    login_as(client, user)

    with app.test_request_context():
        from flask import url_for

        url = url_for("archimate_crud.api_layer_elements", layer=_form_layer_map()["Gap"])

    r = client.get(url, query_string={"element_type": "Gap"})
    assert r.status_code == 200
    rows = r.get_json()["elements"]
    assert any(row["name"] == gap_name for row in rows)


# ----------------------------------------------------------------------
# L3  Requirement written with a verifier key lands in the form layer
# ----------------------------------------------------------------------
def test_requirement_layer_matches_form(client, db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue_verifier_key(db_session, org.id)

    ears = "When a sensor fails the system shall alert the operator."
    r = client.post(
        "/api/v1/verifier/requirements",
        json={"ears_sentence": ears},
        headers=_auth(secret),
    )
    assert r.status_code == 201
    data = r.get_json()["data"]
    # The response does not include a layer key; read the stored row instead.
    from app.models.archimate_core import ArchiMateElement

    stored = db_session.get(ArchiMateElement, data["id"])
    assert stored.layer == _form_layer_map()["Requirement"]


# ----------------------------------------------------------------------
# L4  One-off repair command fixes gaps stored with the wrong layer
# ----------------------------------------------------------------------
def test_repair_gap_layer_command(db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

    # Create a gap with the *old* wrong layer (motivation)
    from app.models.archimate_core import ArchiMateElement

    wrong_gap = ArchiMateElement(
        name="Wrong-layer gap",
        type="Gap",
        layer="motivation",  # incorrect
        organization_id=org.id,
        status="Proposed",
        source_kind="assistant",
        source_ref="legacy",
        source_label="legacy",
    )
    db_session.add(wrong_gap)
    db_session.commit()
    wrong_id = wrong_gap.id

    # Import the CLI command
    from app.commands.repair_keyed_gap_layer import repair_keyed_gap_layer

    runner = app.test_cli_runner()

    # Dry run – should report the row but change nothing
    result = runner.invoke(repair_keyed_gap_layer, [], obj=app)
    assert result.exit_code == 0
    assert str(wrong_id) in result.output
    assert "would update" in result.output.lower()

    # Verify layer unchanged after dry run
    assert db_session.get(ArchiMateElement, wrong_id).layer == "motivation"

    # Apply – should fix the layer
    result = runner.invoke(repair_keyed_gap_layer, ["--apply"], obj=app)
    assert result.exit_code == 0
    assert str(wrong_id) in result.output
    assert "updated" in result.output.lower()

    # Verify layer corrected
    assert db_session.get(ArchiMateElement, wrong_id).layer == _form_layer_map()["Gap"]

    # Second apply – should report 0 changes
    result = runner.invoke(repair_keyed_gap_layer, ["--apply"], obj=app)
    assert result.exit_code == 0
    assert "0" in result.output and "updated" in result.output.lower()


# ----------------------------------------------------------------------
# L5  Missing or foreign key → 401, no row created
# ----------------------------------------------------------------------
def test_gap_post_requires_valid_key(client, db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

    from app.models.archimate_core import ArchiMateElement

    before = db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org.id).count()

    # No key
    r = client.post("/api/v1/verifier/gaps", json={"name": "no key"})
    assert r.status_code == 401
    after = db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org.id).count()
    assert before == after

    # Key bound to different organisation (OrgB)
    other_org = make_org("OrgB")
    _, other_secret = _issue_verifier_key(db_session, other_org.id)
    r = client.post(
        "/api/v1/verifier/gaps", json={"name": "foreign key"}, headers=_auth(other_secret)
    )
    assert r.status_code == 403
    after2 = db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org.id).count()
    assert before == after2
