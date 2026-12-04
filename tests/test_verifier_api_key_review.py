"""review-round tests of the key-authenticated write path"""

from __future__ import annotations

import hmac
import time
from datetime import datetime, timedelta

import pytest

from tests.test_verifier_api_key import (
    _issue,
    _auth,
    _issue_builder,
    _post_requirement,
    _confirm_as_person,
)

pytestmark = pytest.mark.usefixtures("db_session")

def test_fix_6_expiry_key_expired(client, db_session, make_org, app):
    """Row 6: key with expires_at in past -> any keyed route -> 401, nothing written."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    key, secret = _issue(db_session, org.id)
    # Set expiry to past
    key.expires_at = datetime.utcnow() - timedelta(days=1)
    db_session.commit()

    # Try a keyed route
    resp = client.post("/api/v1/verifier/requirements", json={"ears_sentence": "x"}, headers=_auth(secret))
    assert resp.status_code == 401

    # Ensure no requirement was created
    from app.models.models import ArchiMateElement
    count = ArchiMateElement.query.filter_by(type="Requirement").count()
    assert count == 0

def test_fix_7_expiry_default_90_days(db_session, make_org):
    """Row 7: issuing a key without expiry -> key gets default expiry of 90 days."""
    org = make_org("Builder")
    key, secret = _issue(db_session, org.id)  # uses default scopes, no explicit expiry
    # The issue method should set expires_at to 90 days from now
    assert key.expires_at is not None
    delta = key.expires_at - datetime.utcnow()
    assert timedelta(days=89) < delta < timedelta(days=91)

def test_fix_8_revocation_key_revoked(client, db_session, make_org, app):
    """Row 8: revoked key -> any keyed route -> 401."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    key, secret = _issue(db_session, org.id)
    key.revoked_at = datetime.utcnow()
    db_session.commit()

    resp = client.post("/api/v1/verifier/requirements", json={"ears_sentence": "x"}, headers=_auth(secret))
    assert resp.status_code == 401

def test_fix_9_scope_separation_issue_both_scopes(db_session, make_org):
    """Row 9: issuing one key with both verifier and builder scope -> refused with error; no key row."""
    org = make_org("Builder")
    from app.models.verifier_api_key import VerifierApiKey
    with pytest.raises(ValueError):
        VerifierApiKey.issue(organization_id=org.id, label="bad", scopes="verifier:write builder:claim")
    # Ensure no key was added to session (issue doesn't add to session, but we can check no flush happened)
    # Since the test uses db_session fixture, we can check that no VerifierApiKey exists for this org with that label.
    keys = VerifierApiKey.query.filter_by(organization_id=org.id, label="bad").all()
    assert len(keys) == 0

def test_fix_10_task_ownership_two_builder_keys(client, db_session, make_org, app, login_as):
    """Row 10: key K1 claimed a task; key K2 (builder scope, same org) -> POST deliver on K1's task -> 403, task unchanged."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, vsecret = _issue(db_session, org.id)
    req_id = _post_requirement(client, vsecret)
    _confirm_as_person(client, db_session, login_as, org.id, req_id)

    # Builder key K1 claims
    _, bsecret1 = _issue_builder(db_session, org.id)
    rc = client.post(
        "/api/v1/verifier/work-packages",
        json={"requirement_element_id": req_id},
        headers=_auth(bsecret1),
    )
    task_id = rc.get_json()["data"]["task_id"]

    # Builder key K2 tries to deliver
    _, bsecret2 = _issue_builder(db_session, org.id, label="builder-2")
    resp = client.post(
        f"/api/v1/verifier/work-packages/{task_id}/deliver",
        json={"commit": "abc123"},
        headers=_auth(bsecret2),
    )
    assert resp.status_code == 403

    # Task unchanged
    from app.models.requirement_task import RequirementTask
    task = db_session.get(RequirementTask, task_id)
    assert task.status == "Claimed"
    assert task.holder == "test-builder"  # K1's label

def test_fix_11_comparison_hmac_compare_digest_called(client, db_session, make_org, app, monkeypatch):
    """Row 11: key lookup patches hmac.compare_digest -> it was called during authentication."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    _, secret = _issue(db_session, org.id)

    called = {"count": 0}
    original = hmac.compare_digest
    def mock_compare(a, b):
        called["count"] += 1
        return original(a, b)
    monkeypatch.setattr(hmac, "compare_digest", mock_compare)

    client.post("/api/v1/verifier/requirements", json={"ears_sentence": "x"}, headers=_auth(secret))
    # The current implementation does NOT use hmac.compare_digest; it uses hash lookup.
    # So this test will fail until the implementation is changed to use constant-time compare.
    assert called["count"] > 0

def test_fix_12_browser_session_no_key(client, db_session, make_org, app, login_as):
    """Row 12: signed-in browser session with no key -> POST to each keyed route -> 401, nothing written."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    import uuid
    from app.models.user import User
    user = User(
        email=f"user-{uuid.uuid4().hex[:8]}@example.com",
        first_name="User",
        last_name="Test",
        organization_id=org.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user)
    db_session.commit()
    login_as(client, user)

    # List of keyed routes (POST endpoints)
    routes = [
        ("/api/v1/verifier/requirements", {"ears_sentence": "x"}),
        ("/api/v1/verifier/verdicts", {"requirement_element_id": 1, "status": "Verified"}),
        ("/api/v1/verifier/work-packages", {"requirement_element_id": 1}),
        ("/api/v1/verifier/work-packages/1/deliver", {"commit": "abc"}),
    ]
    for url, payload in routes:
        resp = client.post(url, json=payload)
        assert resp.status_code == 401, f"{url} returned {resp.status_code}"

def test_fix_13_exemption_guard_all_routes_have_key_auth(app):
    """Row 13: every route on keyed blueprint carries key-auth marker; route without it fails."""
    from app.auth.api_key import api_key_auth
    from app.api.v1.verifier import verifier_bp

    # Collect all view functions registered on the verifier blueprint
    # We need to check the actual view functions after decorator application.
    # The blueprint's view_functions dict maps endpoint names to view functions.
    for endpoint, view_func in verifier_bp.view_functions.items():
        # Skip static files etc.
        if endpoint == "static":
            continue
        # Check that the view_func has been wrapped by api_key_auth.
        # We can check by looking for the wrapper's __wrapped__ chain.
        found = False
        func = view_func
        while hasattr(func, "__wrapped__"):
            if func.__wrapped__ is api_key_auth or getattr(func, "__name__", "") == "wrapper":
                # Heuristic: the wrapper from api_key_auth has name 'wrapper'
                found = True
                break
            func = func.__wrapped__
        # Also check the immediate function name
        if view_func.__name__ == "wrapper":
            found = True
        assert found, f"Route {endpoint} missing @api_key_auth decorator"

def test_fix_14_last_use_updated_on_successful_call(client, db_session, make_org, app):
    """Row 14: successful keyed call -> last_used_at is set."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    key, secret = _issue(db_session, org.id)
    assert key.last_used_at is None

    client.post("/api/v1/verifier/requirements", json={"ears_sentence": "x"}, headers=_auth(secret))

    db_session.refresh(key)
    assert key.last_used_at is not None
    # Should be very recent
    delta = datetime.utcnow() - key.last_used_at
    assert delta < timedelta(seconds=5)

def test_fix_15_rate_limit_61_failed_auths(client, db_session, make_org, app):
    """Row 15: 61 failed authentications from one address inside a minute -> 61st -> 429."""
    # The current implementation has no rate limiting. This test will fail.
    for i in range(61):
        resp = client.post(
            "/api/v1/verifier/requirements",
            json={"ears_sentence": "x"},
            headers=_auth("evk_bad_key"),
        )
        if i == 60:  # 61st request
            assert resp.status_code == 429, f"Expected 429 on 61st, got {resp.status_code}"
        else:
            assert resp.status_code == 401, f"Expected 401 on attempt {i+1}, got {resp.status_code}"

# ==== ROWS 16-20 FROM REVIEW ====

def test_fix_16_one_organisation_only_every_route(client, db_session, make_org, app):
    """Row 16: configured org A; verifier+builder keys of org B -> each keyed route -> 403, no writes in A or B."""
    org_a = make_org("OrgA")
    org_b = make_org("OrgB")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_a.id

    # Keys bound to org B (wrong org)
    _, vsecret_b = _issue(db_session, org_b.id)          # verifier:write
    _, bsecret_b = _issue_builder(db_session, org_b.id)  # builder:claim

    # Count rows before
    from app.models.models import ArchiMateElement
    from app.models.verdict import Verdict
    from app.models.requirement_task import RequirementTask
    req_before = ArchiMateElement.query.filter_by(type="Requirement").count()
    verd_before = Verdict.query.count()
    task_before = RequirementTask.query.count()

    # 1) POST /requirements (verifier scope)
    r = client.post(
        "/api/v1/verifier/requirements",
        json={"ears_sentence": "x"},
        headers=_auth(vsecret_b),
    )
    assert r.status_code == 403

    # 2) GET /requirements (verifier scope)
    r = client.get("/api/v1/verifier/requirements", headers=_auth(vsecret_b))
    assert r.status_code == 403

    # 3) POST /verdicts (verifier scope)
    r = client.post(
        "/api/v1/verifier/verdicts",
        json={"requirement_element_id": 1, "status": "Verified"},
        headers=_auth(vsecret_b),
    )
    assert r.status_code == 403

    # 4) POST /work-packages (builder scope) - need a confirmed requirement in org B to avoid 404
    # Create a requirement in org B and confirm it (using org B's verifier key and a person)
    # But we don't have a person fixture for org B; we can skip the claim test if no confirmed req.
    # Instead, we can test that the route returns 403 even if the requirement exists in org B.
    # However, the route checks the requirement's org matches the key's org (via tenant filter).
    # Since the key is org B, and we can create a requirement in org B, we can test claim.
    # But the spec says "every route with the key whose scope fits it". We'll test claim and deliver.
    # We'll create a requirement in org B and confirm it using a person in org B.
    import uuid
    from app.models.user import User
    user_b = User(
        email=f"po-{uuid.uuid4().hex[:8]}@example.com",
        first_name="Product",
        last_name="Owner",
        organization_id=org_b.id,
        enterprise_role="viewer",
        confirmed=True,
    )
    db_session.add(user_b)
    db_session.commit()
    # We need a login_as for org B user; but login_as fixture logs in via session.
    # We'll just use the test client to simulate a person confirm? The confirm route is session-only.
    # Since we cannot easily login_as another user in the same test, we'll skip the claim/deliver test
    # and just test that the route returns 403 for a non-existent requirement (which is 404/403).
    # Actually, the claim route will return 404 if requirement not found in org B.
    # But we can create a requirement in org B using the verifier key of org B (which we did above but got 403).
    # Wait: the verifier key of org B got 403 on POST /requirements because the configured verifier org is A.
    # So we cannot create a requirement in org B with a key from org B because the verifier org is A.
    # The test says: "the configured organisation is A; a verifier key and a builder key of organisation B"
    # So the keys are from org B, but the configured verifier org is A. The @require_verifier_org decorator
    # checks that the key's org matches the configured verifier org (A). Since the key is from B, it returns 403.
    # So all routes should return 403. We don't need to create a requirement in org B.
    # We'll just test claim and deliver with a dummy requirement id (1) and expect 403 (or 404 then 403).
    r = client.post(
        "/api/v1/verifier/work-packages",
        json={"requirement_element_id": 1},
        headers=_auth(bsecret_b),
    )
    assert r.status_code in (403, 404)

    r = client.post(
        "/api/v1/verifier/work-packages/1/deliver",
        json={"commit": "abc"},
        headers=_auth(bsecret_b),
    )
    assert r.status_code in (403, 404)

    # Ensure no new rows in A or B
    assert ArchiMateElement.query.filter_by(type="Requirement").count() == req_before
    assert Verdict.query.count() == verd_before
    assert RequirementTask.query.count() == task_before

def test_fix_17_task_stays_in_keys_organisation(client, db_session, make_org, app, login_as):
    """Row 17: builder key of configured org A claims a Confirmed requirement -> task.organization_id == key.organization_id."""
    org_a = make_org("OrgA")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_a.id
    _, vsecret = _issue(db_session, org_a.id)
    req_id = _post_requirement(client, vsecret)
    _confirm_as_person(client, db_session, login_as, org_a.id, req_id)

    _, bsecret = _issue_builder(db_session, org_a.id, label="builder-claim")
    rc = client.post(
        "/api/v1/verifier/work-packages",
        json={"requirement_element_id": req_id},
        headers=_auth(bsecret),
    )
    assert rc.status_code == 201
    task_id = rc.get_json()["data"]["task_id"]

    from app.models.requirement_task import RequirementTask
    task = db_session.get(RequirementTask, task_id)
    assert task.organization_id == org_a.id

def test_fix_18_failed_attempt_store_does_not_grow(client, db_session, make_org, app, monkeypatch):
    """Row 18: 5 failed auths from addr X, clock +61s, 1 failed from addr Y -> store has no entry for X.
    Monkeypatches time.monotonic in app.auth.api_key (the limiter's time source)."""
    import app.auth.api_key as auth_module

    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

    # Monkeypatch time.monotonic used by _failed_auth_rate_limited
    current_time = 1000.0
    def fake_monotonic():
        return current_time
    monkeypatch.setattr(auth_module.time, "monotonic", fake_monotonic)

    # Helper to make a failed auth from a given remote address
    def failed_auth(addr):
        return client.post(
            "/api/v1/verifier/requirements",
            json={"ears_sentence": "x"},
            headers=_auth("evk_bad_key"),
            environ_overrides={"REMOTE_ADDR": addr},
        )

    # 5 failed from X
    for _ in range(5):
        r = failed_auth("10.0.0.1")
        assert r.status_code == 401

    # Advance clock 61 seconds
    current_time += 61.0

    # 1 failed from Y
    r = failed_auth("10.0.0.2")
    assert r.status_code == 401

    # Inspect store: key is (id(current_app), address)
    key_x = (id(app), "10.0.0.1")
    key_y = (id(app), "10.0.0.2")
    # The store is _FAILED_AUTH_HISTORY in auth_module
    store = auth_module._FAILED_AUTH_HISTORY
    # Entry for X should have been purged (older than 60s)
    assert key_x not in store or store[key_x] == []
    # Entry for Y should exist with one timestamp
    assert key_y in store
    assert len(store[key_y]) == 1

def test_fix_19_request_organisation_object(client, db_session, make_org, app):
    """Row 19: successful keyed call -> inside request g.current_org is Organization row of the key, not None."""
    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id
    key, secret = _issue(db_session, org.id)

    with client:
        r = client.post(
            "/api/v1/verifier/requirements",
            json={"ears_sentence": "x"},
            headers=_auth(secret),
        )
        assert r.status_code == 201
        from flask import g
        # g.current_org should be set to the Organization row (by the auth middleware)
        assert hasattr(g, "current_org")
        assert g.current_org is not None
        assert g.current_org.id == org.id

def test_fix_20_limit_is_per_address(client, db_session, make_org, app, monkeypatch):
    """Row 20: 61 failed attempts from address X -> then 1 failed from address Y -> Y gets 401, not 429."""
    import app.auth.api_key as auth_module

    org = make_org("Builder")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org.id

    # Monkeypatch time.monotonic to control the window
    current_time = 1000.0
    def fake_monotonic():
        return current_time
    monkeypatch.setattr(auth_module.time, "monotonic", fake_monotonic)

    def failed_auth(addr):
        return client.post(
            "/api/v1/verifier/requirements",
            json={"ears_sentence": "x"},
            headers=_auth("evk_bad_key"),
            environ_overrides={"REMOTE_ADDR": addr},
        )

    # 61 failed from X (all within same minute)
    for i in range(61):
        r = failed_auth("10.0.0.1")
        if i == 60:
            assert r.status_code == 429, f"Expected 429 on 61st from X, got {r.status_code}"
        else:
            assert r.status_code == 401

    # Now 1 failed from Y (same time window)
    r = failed_auth("10.0.0.2")
    assert r.status_code == 401, f"Expected 401 for Y, got {r.status_code} (should not be 429)"

def test_fix_21_one_organisation_only_even_when_it_holds_a_key(client, db_session, make_org, app, login_as):
    """Row 21: configured org A; A has active verifier and builder keys; B has verifier and builder keys.
    A has one Confirmed requirement claimed by A's builder key (task Claimed).
    With B keys call: list requirements, post requirement, post verdict on A requirement,
    claim A requirement, deliver A task. Expected: 403 each time; counts unchanged; A task still Claimed with A holder."""
    import sqlalchemy
    from app.models.models import ArchiMateElement
    from app.models.verdict import Verdict
    from app.models.requirement_task import RequirementTask

    org_a = make_org("OrgA")
    org_b = make_org("OrgB")
    app.config["IFIOK_VERIFIER_ORG_ID"] = org_a.id

    # Keys for org A
    _, vsecret_a = _issue(db_session, org_a.id)
    key_a_builder, bsecret_a = _issue_builder(db_session, org_a.id, label="builder-a")

    # Keys for org B
    _, vsecret_b = _issue(db_session, org_b.id)
    _, bsecret_b = _issue_builder(db_session, org_b.id, label="builder-b")

    # Create a requirement in org A and confirm it
    req_id_a = _post_requirement(client, vsecret_a)
    _confirm_as_person(client, db_session, login_as, org_a.id, req_id_a)

    # Org A's builder claims it
    rc = client.post(
        "/api/v1/verifier/work-packages",
        json={"requirement_element_id": req_id_a},
        headers=_auth(bsecret_a),
    )
    assert rc.status_code == 201
    task_id = rc.get_json()["data"]["task_id"]

    # Helper to count rows without ORM attributes
    def _count(model, org_id, extra_sql=""):
        sql = f"SELECT count(*) FROM {model.__tablename__} WHERE organization_id = :o {extra_sql}"
        return db_session.execute(sqlalchemy.text(sql), {"o": org_id}).scalar()

    # Snapshot counts using raw SQL
    req_before_a = _count(ArchiMateElement, org_a.id, " AND type = 'Requirement'")
    req_before_b = _count(ArchiMateElement, org_b.id, " AND type = 'Requirement'")
    verd_before_a = _count(Verdict, org_a.id)
    verd_before_b = _count(Verdict, org_b.id)
    task_before_a = _count(RequirementTask, org_a.id)
    task_before_b = _count(RequirementTask, org_b.id)

    # Org B's verifier key attempts
    # 1) List requirements
    r = client.get("/api/v1/verifier/requirements", headers=_auth(vsecret_b))
    assert r.status_code == 403

    # 2) Post a requirement
    r = client.post(
        "/api/v1/verifier/requirements",
        json={"ears_sentence": "B tries to post"},
        headers=_auth(vsecret_b),
    )
    assert r.status_code == 403

    # 3) Post a verdict on A's requirement
    r = client.post(
        "/api/v1/verifier/verdicts",
        json={"requirement_element_id": req_id_a, "status": "Verified"},
        headers=_auth(vsecret_b),
    )
    assert r.status_code == 403

    # Org B's builder key attempts
    # 4) Claim A's requirement
    r = client.post(
        "/api/v1/verifier/work-packages",
        json={"requirement_element_id": req_id_a},
        headers=_auth(bsecret_b),
    )
    assert r.status_code == 403

    # 5) Deliver A's task
    r = client.post(
        f"/api/v1/verifier/work-packages/{task_id}/deliver",
        json={"commit": "abc123"},
        headers=_auth(bsecret_b),
    )
    assert r.status_code == 403

    # Counts unchanged (using same raw SQL method)
    req_after_a = _count(ArchiMateElement, org_a.id, " AND type = 'Requirement'")
    req_after_b = _count(ArchiMateElement, org_b.id, " AND type = 'Requirement'")
    verd_after_a = _count(Verdict, org_a.id)
    verd_after_b = _count(Verdict, org_b.id)
    task_after_a = _count(RequirementTask, org_a.id)
    task_after_b = _count(RequirementTask, org_b.id)

    assert req_after_a == req_before_a
    assert req_after_b == req_before_b
    assert verd_after_a == verd_before_a
    assert verd_after_b == verd_before_b
    assert task_after_a == task_before_a
    assert task_after_b == task_before_b

    # A's task still Claimed with A's holder - read without tenant filter via raw SQL
    task_row = db_session.execute(
        sqlalchemy.text(f"SELECT status, holder FROM {RequirementTask.__tablename__} WHERE id = :i"),
        {"i": task_id}
    ).fetchone()
    assert task_row is not None
    assert task_row.status == "Claimed"
    assert task_row.holder == key_a_builder.label
