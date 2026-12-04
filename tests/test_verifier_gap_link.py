"""Verifier write-path (ENT-V): gap and link routes.

Proves the security-critical behaviour before the feature can deploy:
- no key / bad key / wrong scope / wrong org -> 401/403
- Gap elements are created Proposed, layer motivation, scoped to the verifier org
- Gap listing is org-isolated
- Links (Relationships) are created with validated kinds, org-isolated,
  idempotent on duplicate, and reject cross-org or self-referential pairs.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.test_verifier_api_key import _issue, _issue_builder, _auth, _post_requirement

pytestmark = pytest.mark.usefixtures("db_session")


# ──────────────────────────────────────────────
# Gaps
# ──────────────────────────────────────────────
def test_g1_post_gap_creates_element(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    r = client.post(
        "/api/v1/verifier/gaps",
        json={"name": "Performance gap", "description": "Latency too high"},
        headers=_auth(secret),
    )
    assert r.status_code == 201
    data = r.get_json()["data"]
    assert "id" in data
    gap_id = data["id"]

    # Verify via raw SQL with explicit org predicate
    row = db_session.execute(
        text(
            "SELECT id, type, layer, status, source_kind, source_label, organization_id "
            "FROM archimate_elements WHERE id = :id AND organization_id = :org"
        ),
        {"id": gap_id, "org": org.id},
    ).fetchone()
    assert row is not None
    assert row.type == "Gap"
    assert row.layer == "motivation"
    assert row.status == "Proposed"
    assert row.source_kind == "assistant"
    assert row.source_label == "test-verifier"
    assert row.organization_id == org.id


def test_g2_post_gap_blank_name_is_400(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    for payload in ({}, {"name": ""}, {"name": "   "}):
        r = client.post("/api/v1/verifier/gaps", json=payload, headers=_auth(secret))
        assert r.status_code == 400

    # Ensure no Gap was written
    count = db_session.execute(
        text("SELECT count(*) FROM archimate_elements WHERE type = 'Gap' AND organization_id = :org"),
        {"org": org.id},
    ).scalar()
    assert count == 0


def test_g3_list_gaps_is_org_isolated(client, db_session, make_org, app):
    org = make_org("Builder")
    other = make_org("Other")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    # Two gaps via the key
    client.post("/api/v1/verifier/gaps", json={"name": "Gap A"}, headers=_auth(secret))
    client.post("/api/v1/verifier/gaps", json={"name": "Gap B"}, headers=_auth(secret))

    # One gap written directly for another organisation
    from app.services.archimate_backbone import create_backbone_element

    create_backbone_element(
        element_type="Gap",
        layer="motivation",
        name="Foreign Gap",
        description="",
        organization_id=other.id,
    )
    db_session.commit()

    r = client.get("/api/v1/verifier/gaps", headers=_auth(secret))
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert len(data) == 2
    names = {g["name"] for g in data}
    assert names == {"Gap A", "Gap B"}

    # Raw SQL count for the verifier org
    count = db_session.execute(
        text("SELECT count(*) FROM archimate_elements WHERE type = 'Gap' AND organization_id = :org"),
        {"org": org.id},
    ).scalar()
    assert count == 2


def test_g4_post_gap_with_builder_key_is_403(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue_builder(db_session, org.id)

    r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(secret))
    assert r.status_code == 403

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_elements WHERE type = 'Gap' AND organization_id = :org"),
        {"org": org.id},
    ).scalar()
    assert count == 0


def test_g5_post_gap_no_key_or_wrong_org(client, db_session, make_org, app):
    org = make_org("Builder")
    other = make_org("Other")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)
    _, other_secret = _issue(db_session, other.id)

    # No key
    r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"})
    assert r.status_code == 401

    # Key bound to another organisation
    r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(other_secret))
    assert r.status_code == 403

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_elements WHERE type = 'Gap' AND organization_id = :org"),
        {"org": org.id},
    ).scalar()
    assert count == 0


# ──────────────────────────────────────────────
# Links (Relationships)
# ──────────────────────────────────────────────
def test_l1_post_link_creates_association(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)
    gap_r = client.post("/api/v1/verifier/gaps", json={"name": "Gap for link"}, headers=_auth(secret))
    gap_id = gap_r.get_json()["data"]["id"]

    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id},
        headers=_auth(secret),
    )
    assert r.status_code == 201
    data = r.get_json()["data"]
    assert "id" in data
    link_id = data["id"]

    # Verify via raw SQL
    row = db_session.execute(
        text(
            "SELECT id, source_id, target_id, type "
            "FROM archimate_relationships WHERE id = :id"
        ),
        {"id": link_id},
    ).fetchone()
    assert row is not None
    assert row.source_id == req_id
    assert row.target_id == gap_id
    assert row.type == "association"
    # Relationship table has no organization_id column; isolation is via source/target elements
    # Verify BOTH end elements belong to the organisation of the key
    src_org = db_session.execute(
        text("SELECT organization_id FROM archimate_elements WHERE id = :id"),
        {"id": req_id},
    ).scalar()
    tgt_org = db_session.execute(
        text("SELECT organization_id FROM archimate_elements WHERE id = :id"),
        {"id": gap_id},
    ).scalar()
    assert src_org == org.id
    assert tgt_org == org.id


def test_l2_post_link_with_realization_kind(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)
    gap_r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(secret))
    gap_id = gap_r.get_json()["data"]["id"]

    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id, "kind": "realization"},
        headers=_auth(secret),
    )
    assert r.status_code == 201
    link_id = r.get_json()["data"]["id"]

    row = db_session.execute(
        text("SELECT type FROM archimate_relationships WHERE id = :id"),
        {"id": link_id},
    ).fetchone()
    assert row.type == "realization"


def test_l3_post_link_invalid_kind_is_400(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)
    gap_r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(secret))
    gap_id = gap_r.get_json()["data"]["id"]

    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id, "kind": "not-a-kind"},
        headers=_auth(secret),
    )
    assert r.status_code == 400

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_relationships WHERE source_id = :s AND target_id = :t"),
        {"s": req_id, "t": gap_id},
    ).scalar()
    assert count == 0


def test_l4_post_link_target_other_org_is_404(client, db_session, make_org, app):
    org = make_org("Builder")
    other = make_org("Other")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)

    # Create a Gap in another organisation directly
    from app.services.archimate_backbone import create_backbone_element

    foreign_gap = create_backbone_element(
        element_type="Gap",
        layer="motivation",
        name="Foreign Gap",
        description="",
        organization_id=other.id,
    )
    db_session.commit()

    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": foreign_gap.id},
        headers=_auth(secret),
    )
    assert r.status_code == 404

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_relationships WHERE source_id = :s"),
        {"s": req_id},
    ).scalar()
    assert count == 0


def test_l5_post_link_self_reference_is_400(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)

    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": req_id},
        headers=_auth(secret),
    )
    assert r.status_code == 400

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_relationships WHERE source_id = :s AND target_id = :t"),
        {"s": req_id, "t": req_id},
    ).scalar()
    assert count == 0


def test_l6_post_link_idempotent(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    req_id = _post_requirement(client, secret)
    gap_r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(secret))
    gap_id = gap_r.get_json()["data"]["id"]

    # First POST
    r1 = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id},
        headers=_auth(secret),
    )
    assert r1.status_code == 201
    link_id = r1.get_json()["data"]["id"]

    # Second POST with same pair
    r2 = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id},
        headers=_auth(secret),
    )
    assert r2.status_code == 200
    assert r2.get_json()["data"]["id"] == link_id

    # Still only one row
    count = db_session.execute(
        text("SELECT count(*) FROM archimate_relationships WHERE source_id = :s AND target_id = :t"),
        {"s": req_id, "t": gap_id},
    ).scalar()
    assert count == 1


def test_l7_post_link_builder_key_or_no_key(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)
    _, builder_secret = _issue_builder(db_session, org.id)

    req_id = _post_requirement(client, secret)
    gap_r = client.post("/api/v1/verifier/gaps", json={"name": "Gap"}, headers=_auth(secret))
    gap_id = gap_r.get_json()["data"]["id"]

    # Builder key
    r = client.post(
        "/api/v1/verifier/links",
        json={"source_id": req_id, "target_id": gap_id},
        headers=_auth(builder_secret),
    )
    assert r.status_code == 403

    # No key
    r = client.post("/api/v1/verifier/links", json={"source_id": req_id, "target_id": gap_id})
    assert r.status_code == 401

    count = db_session.execute(
        text("SELECT count(*) FROM archimate_relationships WHERE source_id = :s"),
        {"s": req_id},
    ).scalar()
    assert count == 0


def test_l8_post_link_missing_ids_is_400(client, db_session, make_org, app):
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    for payload in ({}, {"source_id": 1}, {"target_id": 2}):
        r = client.post("/api/v1/verifier/links", json=payload, headers=_auth(secret))
        assert r.status_code == 400
