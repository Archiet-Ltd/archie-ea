"""Verifier write-path hardening: Gap endpoints (ENT-V-GAP).

Hardening tests for POST /api/v1/verifier/gaps covering validation edge cases.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.usefixtures("db_session")


def _issue(db_session, org_id, scopes="verifier:write", label="test-verifier"):
    from app.models.verifier_api_key import VerifierApiKey

    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes=scopes)
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth(secret):
    return {"Authorization": f"Bearer {secret}"}


def _post_gap(client, secret, body):
    return client.post("/api/v1/verifier/gaps", json=body, headers=_auth(secret))


def _count_gaps(db_session, org_id):
    from app.models.models import ArchiMateElement
    return ArchiMateElement.query.filter_by(type="Gap", organization_id=org_id).count()


# ==== H1: JSON body is a list [1, 2] ====
def test_h1_post_gap_body_is_list_returns_422(client, db_session, make_org, app):
    """H1: the JSON body is a list: [1, 2] -> HTTP 422, body names that a JSON object is required; no element created."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = [1, 2]
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "object" in str(data).lower() or "json" in str(data).lower() or "dict" in str(data).lower()
    assert after == before


# ==== H2: name is integer 123 ====
def test_h2_post_gap_name_integer_returns_422(client, db_session, make_org, app):
    """H2: {"name": 123, "closing_condition": "c"} -> HTTP 422 naming the field name; no element created."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = {"name": 123, "closing_condition": "c"}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "name" in str(data).lower()
    assert after == before


# ==== H3: closing_condition is array ["x"] ====
def test_h3_post_gap_closing_condition_array_returns_422(client, db_session, make_org, app):
    """H3: {"name": "g", "closing_condition": ["x"]} -> HTTP 422 naming closing_condition."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = {"name": "g", "closing_condition": ["x"]}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "closing_condition" in str(data).lower()
    assert after == before


# ==== H4: requirement_id is array [1, 2] ====
def test_h4_post_gap_requirement_id_array_returns_422(client, db_session, make_org, app):
    """H4: {"name": "g", "closing_condition": "c", "requirement_id": [1, 2]} -> HTTP 422 naming requirement_id (not 500)."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = {"name": "g", "closing_condition": "c", "requirement_id": [1, 2]}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "requirement_id" in str(data).lower()
    assert after == before


# ==== H5: requirement_id is object {"a": 1} ====
def test_h5_post_gap_requirement_id_object_returns_422(client, db_session, make_org, app):
    """H5: {"name": "g", "closing_condition": "c", "requirement_id": {"a": 1}} -> HTTP 422 naming requirement_id."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = {"name": "g", "closing_condition": "c", "requirement_id": {"a": 1}}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "requirement_id" in str(data).lower()
    assert after == before


# ==== H6: closing_condition of 20001 characters ====
def test_h6_post_gap_closing_condition_over_limit_returns_422(client, db_session, make_org, app):
    """H6: closing_condition of 20001 characters -> HTTP 422 naming closing_condition and the limit 20000."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    long_cc = "x" * 20001
    body = {"name": "g", "closing_condition": long_cc}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "closing_condition" in str(data).lower()
    assert "20000" in str(data)
    assert after == before


# ==== H7: difference of 20001 characters ====
def test_h7_post_gap_difference_over_limit_returns_422(client, db_session, make_org, app):
    """H7: difference of 20001 characters (valid name and closing_condition) -> HTTP 422 naming difference."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    long_diff = "x" * 20001
    body = {"name": "g", "closing_condition": "c", "difference": long_diff}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 422, r.get_data(as_text=True)
    data = r.get_json()
    assert "difference" in str(data).lower()
    assert after == before


# ==== H8: closing_condition of exactly 20000 characters ====
def test_h8_post_gap_closing_condition_at_limit_returns_201(client, db_session, make_org, app):
    """H8: closing_condition of exactly 20000 characters, valid name -> HTTP 201 (the limit is inclusive) and the element exists."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    cc_20000 = "x" * 20000
    body = {"name": "g", "closing_condition": cc_20000}
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 201, r.get_data(as_text=True)
    data = r.get_json()["data"]
    assert "id" in data
    assert after == before + 1


# ==== H9: existing valid request from test_verifier_gaps.py ====
def test_h9_post_gap_valid_existing_still_works(client, db_session, make_org, app):
    """H9: the existing valid request from test_verifier_gaps.py -> still HTTP 201, status Proposed."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    before = _count_gaps(db_session, org.id)
    body = {
        "name": "Gap: missing audit trail",
        "difference": "Current system lacks audit logging for admin actions",
        "closing_condition": "Audit log captures all admin actions with user, timestamp, and action",
        "date": "2026-01-15",
    }
    r = _post_gap(client, secret, body)
    after = _count_gaps(db_session, org.id)

    assert r.status_code == 201, r.get_data(as_text=True)
    data = r.get_json()["data"]
    assert "id" in data
    assert after == before + 1

    # Verify status is Proposed
    from app.models.models import ArchiMateElement
    gap = db_session.get(ArchiMateElement, data["id"])
    assert gap is not None
    assert gap.status == "Proposed"
