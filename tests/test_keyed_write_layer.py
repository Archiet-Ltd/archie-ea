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
def test_repair_keyed_gap_layer_command(db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

    from app.models.archimate_core import ArchiMateElement

    # Keyed row: written by the keyed route (source_kind="assistant", source_ref set)
    keyed_gap = ArchiMateElement(
        name="Keyed gap wrong layer",
        type="Gap",
        layer="motivation",  # incorrect
        organization_id=org.id,
        status="Proposed",
        source_kind="assistant",
        source_ref="legacy-keyed",
        source_label="legacy",
    )
    # Hand-typed row: source_kind not "assistant"
    hand_gap = ArchiMateElement(
        name="Hand-typed gap",
        type="Gap",
        layer="motivation",
        organization_id=org.id,
        status="Proposed",
        source_kind="user",
        source_ref="",
        source_label="user",
    )
    db_session.add_all([keyed_gap, hand_gap])
    db_session.commit()
    keyed_id = keyed_gap.id
    hand_id = hand_gap.id

    runner = app.test_cli_runner()

    # Dry run (report mode) – should report only the keyed row
    result = runner.invoke(args=["repair-keyed-gap-layer"], obj=app)
    assert result.exit_code == 0
    assert str(keyed_id) in result.output
    assert str(hand_id) not in result.output
    assert "would update" in result.output.lower()

    # Verify layers unchanged after dry run
    assert db_session.get(ArchiMateElement, keyed_id).layer == "motivation"
    assert db_session.get(ArchiMateElement, hand_id).layer == "motivation"

    # Apply – should fix only the keyed row
    result = runner.invoke(args=["repair-keyed-gap-layer", "--apply"], obj=app)
    assert result.exit_code == 0
    assert str(keyed_id) in result.output
    assert str(hand_id) not in result.output
    assert "updated" in result.output.lower()

    # Verify keyed row corrected, hand-typed row unchanged
    assert db_session.get(ArchiMateElement, keyed_id).layer == _form_layer_map()["Gap"]
    assert db_session.get(ArchiMateElement, hand_id).layer == "motivation"

    # Second apply – should report 0 changes
    result = runner.invoke(args=["repair-keyed-gap-layer", "--apply"], obj=app)
    assert result.exit_code == 0
    assert "0" in result.output and "updated" in result.output.lower()


# ----------------------------------------------------------------------
# L5  Missing or foreign key → 401, no row created for either org
# ----------------------------------------------------------------------
def test_gap_post_requires_valid_key(client, db_session, make_org, app):
    org_a = make_org("OrgA")
    org_b = make_org("OrgB")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_a.id

    from app.models.archimate_core import ArchiMateElement

    # Issue a key for OrgB (foreign key)
    _, other_secret = _issue_verifier_key(db_session, org_b.id)

    # Helper to count gaps for an org
    def gap_count(org_id):
        return db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org_id).count()

    before_a = gap_count(org_a.id)
    before_b = gap_count(org_b.id)

    # 1. Missing key
    r = client.post("/api/v1/verifier/gaps", json={"name": "no key"})
    assert r.status_code == 401

    # 2. Foreign key (OrgB's key used while config expects OrgA)
    r = client.post(
        "/api/v1/verifier/gaps", json={"name": "foreign key"}, headers=_auth(other_secret)
    )
    assert r.status_code == 403

    after_a = gap_count(org_a.id)
    after_b = gap_count(org_b.id)

    assert before_a == after_a
    assert before_b == after_b


# ----------------------------------------------------------------------
# L6  Missing type-to-layer map entry → route 5xx, command non-zero, no "unknown" layer
# ----------------------------------------------------------------------
def test_gap_layer_map_missing_refuses_write_and_repair(monkeypatch, client, db_session, make_org, app):
    org = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue_verifier_key(db_session, org.id)

    from app.services.archimate_validity_service import _TYPE_LAYER, _normalize_type

    # Remove Gap from the map
    gap_key = _normalize_type("Gap")
    original_layer = _TYPE_LAYER.pop(gap_key, None)
    try:
        # 1. POST /gaps with valid key should fail with 5xx and write no row
        from app.models.archimate_core import ArchiMateElement

        before = db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org.id).count()

        r = client.post(
            "/api/v1/verifier/gaps",
            json={"name": "map missing"},
            headers=_auth(secret),
        )
        assert 500 <= r.status_code < 600

        after = db_session.query(ArchiMateElement).filter_by(type="Gap", organization_id=org.id).count()
        assert before == after

        # 2. CLI command with --apply should exit non-zero and change no row
        # Create a keyed gap in the wrong layer (motivation) to attempt repair
        keyed_gap = ArchiMateElement(
            name="Keyed gap for repair",
            type="Gap",
            layer="motivation",
            organization_id=org.id,
            status="Proposed",
            source_kind="assistant",
            source_ref="legacy-keyed",
            source_label="legacy",
        )
        db_session.add(keyed_gap)
        db_session.commit()
        keyed_id = keyed_gap.id

        runner = app.test_cli_runner()
        result = runner.invoke(args=["repair-keyed-gap-layer", "--apply"], obj=app)
        assert result.exit_code != 0
        # Row should remain unchanged (still motivation, not "unknown")
        assert db_session.get(ArchiMateElement, keyed_id).layer == "motivation"
    finally:
        # Restore map
        if original_layer is not None:
            _TYPE_LAYER[gap_key] = original_layer
