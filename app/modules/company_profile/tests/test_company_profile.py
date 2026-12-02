"""Company Brain Slice 1: seller-side company profile.

One test per requirement (ECB-01..06, 20, 21, 30, 31, 32) plus the RL-39
failure behaviours. Each asserts the behaviour the requirement states, so it
fails against an implementation that omits the behaviour.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta

import pytest

from app.datetime_helpers import utcnow
from app.models.company_profile import ProfileAuditLog, ProfileFact
from app.models.org_role import OrgRole
from app.modules.company_profile.catalogue import FIELD_CATALOGUE, REDACTED, REQUIRED_KEYS
from app.modules.company_profile.services import profile_service as svc

pytestmark = pytest.mark.usefixtures("db_session")


# ── helpers ───────────────────────────────────────────────────────────────────


def _user(db_session, org, role):
    from app.models.user import User

    user = User(
        email=f"{role}-{uuid.uuid4().hex[:10]}@example.com",
        first_name=role,
        organization_id=org.id,
        confirmed=True,
    )
    db_session.add(user)
    db_session.flush()
    OrgRole.set_role(org.id, user.id, role)
    return user


class World:
    """One organisation with an admin, an architect and a viewer, and one legal entity."""

    def __init__(self, db_session, make_org, label="a"):
        self.org = make_org(label)
        self.admin = _user(db_session, self.org, "org_admin")
        self.architect = _user(db_session, self.org, "architect")
        self.viewer = _user(db_session, self.org, "viewer")
        self.as_admin = svc.Actor.for_user(self.admin, self.org.id)
        self.as_architect = svc.Actor.for_user(self.architect, self.org.id)
        self.as_viewer = svc.Actor.for_user(self.viewer, self.org.id)
        self.entity = svc.create_entity(self.org.id, self.as_admin, f"Test Ltd {label}", "GB", "12345678")
        db_session.flush()

    def fact(self, key, value, visibility="private", confirmed=True, entity=None, **kw):
        entity = entity or self.entity
        svc.set_fact(
            self.org.id, self.as_admin, entity.id, key, value,
            source="Companies House", confirm=confirmed, **kw,
        )
        if visibility != "private":
            svc.set_fact_visibility(self.org.id, self.as_admin, entity.id, key, visibility, kw.get("person_ref"))


@pytest.fixture
def world(db_session, make_org):
    return World(db_session, make_org)


def _csrf_headers(client):
    body = client.get("/share/artefacts").get_data(as_text=True)
    match = re.search(r'name="csrf-token" content="([^"]+)"', body)
    assert match, "no csrf-token meta tag rendered"
    return {"X-CSRFToken": match.group(1)}


# ── ECB-01 ────────────────────────────────────────────────────────────────────


def test_ecb01_every_catalogue_field_round_trips_with_metadata(world):
    for key, spec in FIELD_CATALOGUE.items():
        kw = {"person_ref": "p1"} if spec.personal else {}
        world.fact(key, "x" if key != "vat_status" else {"status": "registered", "number": "GB123"}, **kw)

    profile = svc.read_admin(world.org.id, world.entity.id)
    stored = {(f["key"], f["person_ref"]): f for f in profile["facts"]}
    assert len(stored) == len(FIELD_CATALOGUE)
    for fact in profile["facts"]:
        assert fact["visibility"] == "private"
        assert fact["source"] == "Companies House"
        assert fact["confirmed_at"] and fact["confirmed_by_user_id"] == world.admin.id
    assert profile["missing_required"] == []


def test_ecb01_missing_required_fields_are_reported(world):
    world.fact("legal_name", "Test Ltd")
    missing = svc.read_admin(world.org.id, world.entity.id)["missing_required"]
    assert set(missing) == set(REQUIRED_KEYS) - {"legal_name"}


def test_ecb01_unknown_field_and_personal_without_person_ref_are_refused(world):
    with pytest.raises(svc.ValidationFailed):
        svc.set_fact(world.org.id, world.as_admin, world.entity.id, "favourite_colour", "blue")
    with pytest.raises(svc.ValidationFailed):
        svc.set_fact(world.org.id, world.as_admin, world.entity.id, "director", "Jane Doe")


# ── ECB-02 ────────────────────────────────────────────────────────────────────


def _cover(world, **overrides):
    args = dict(
        cover_type="public_liability", insurer="Acme Insurance", policy_number="PL-1",
        indemnity_limit=5_000_000, start_date=date.today() - timedelta(days=30),
        expiry_date=date.today() + timedelta(days=300), certificate_ref="doc://cert-1",
        source="Insurer certificate", confirm=True,
    )
    args.update(overrides)
    return svc.add_insurance(world.org.id, world.as_admin, world.entity.id, **args)


def test_ecb02_insurance_is_recorded_and_listed(world):
    cover = _cover(world)
    listed = svc.read_admin(world.org.id, world.entity.id)["insurance"]
    assert [c["id"] for c in listed] == [cover.id]
    assert listed[0]["policy_number"] == "PL-1" and listed[0]["indemnity_limit"] == "5000000.00"


def test_ecb02_indemnity_limit_must_be_a_non_negative_number(world):
    for bad in ("lots", -5):
        with pytest.raises(svc.ValidationFailed):
            _cover(world, indemnity_limit=bad)


def test_ecb02_publishing_without_period_or_certificate_is_refused(world):
    no_cert = _cover(world, certificate_ref=None)
    no_period = _cover(world, start_date=None, expiry_date=None)
    for cover in (no_cert, no_period):
        with pytest.raises(svc.ValidationFailed):
            svc.set_insurance_visibility(world.org.id, world.as_admin, cover.id, "public")
    complete = _cover(world)
    svc.set_insurance_visibility(world.org.id, world.as_admin, complete.id, "public")


def test_ecb02_expired_cover_never_leaves(world):
    cover = _cover(world, start_date=date.today() - timedelta(days=400), expiry_date=date.today() - timedelta(days=1))
    svc.set_insurance_visibility(world.org.id, world.as_admin, cover.id, "public")
    assert svc.read_profile(world.org.id, "public", world.entity.id)["insurance"] == []


# ── ECB-03 ────────────────────────────────────────────────────────────────────


def test_ecb03_vat_reads_number_not_registered_or_nothing(db_session, make_org):
    registered, declared_none, blank = (World(db_session, make_org, label) for label in ("v1", "v2", "v3"))
    registered.fact("vat_status", {"status": "registered", "number": "GB123456789"}, visibility="public")
    declared_none.fact("vat_status", {"status": "not_registered"}, visibility="public")
    blank.fact("legal_name", "Blank Ltd", visibility="public")  # VAT never recorded

    for scope in ("public", "shared"):
        assert svc.read_profile(registered.org.id, scope)["facts"]["vat_status"] == "GB123456789"
        assert svc.read_profile(declared_none.org.id, scope)["facts"]["vat_status"] == "not VAT registered"
        assert "vat_status" not in svc.read_profile(blank.org.id, scope)["facts"]


def test_ecb03_vat_registered_needs_a_number_and_unconfirmed_never_reads_as_not_registered(world):
    with pytest.raises(svc.ValidationFailed):
        svc.set_fact(world.org.id, world.as_admin, world.entity.id, "vat_status", {"status": "registered"})
    # recorded but not confirmed: cannot be promoted, so can never be read as "not VAT registered"
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "vat_status", {"status": "not_registered"}, source="HMRC")
    with pytest.raises(svc.ValidationFailed):
        svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "vat_status", "public")
    assert "vat_status" not in svc.read_profile(world.org.id, "shared", world.entity.id)["facts"]


# ── ECB-04 ────────────────────────────────────────────────────────────────────


def test_ecb04_visibility_filter_by_scope_and_default_private(world):
    world.fact("legal_name", "A", visibility="private")
    world.fact("company_number", "B", visibility="internal")
    world.fact("registered_office", "C", visibility="shared")
    world.fact("trading_address", "D", visibility="public")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "sic_code", "62020", source="CH", confirm=True)

    assert ProfileFact.query.filter_by(organization_id=world.org.id, key="sic_code").one().visibility == "private"
    assert set(svc.read_profile(world.org.id, "public", world.entity.id)["facts"]) == {"trading_address"}
    assert set(svc.read_profile(world.org.id, "shared", world.entity.id)["facts"]) == {
        "registered_office", "trading_address",
    }


def test_ecb04_unknown_scope_and_visibility_are_refused(world):
    with pytest.raises(svc.ValidationFailed):
        svc.read_profile(world.org.id, "internal", world.entity.id)
    world.fact("legal_name", "A")
    with pytest.raises(svc.ValidationFailed):
        svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "legal_name", "world")


# ── ECB-05 ────────────────────────────────────────────────────────────────────


def test_ecb05_provenance_is_stored_and_required_for_promotion(world):
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "Test Ltd")
    with pytest.raises(svc.ValidationFailed):  # no source, no confirmation
        svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "legal_name", "public")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "Test Ltd", source="Companies House")
    with pytest.raises(svc.ValidationFailed):  # source but not confirmed
        svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "legal_name", "public")

    fact = svc.confirm_fact(world.org.id, world.as_admin, world.entity.id, "legal_name")
    assert fact.source == "Companies House"
    assert fact.confirmed_by_user_id == world.admin.id and fact.confirmed_at is not None
    svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "legal_name", "public")


def test_ecb05_editing_a_value_clears_its_confirmation(world):
    world.fact("legal_name", "Old Ltd", visibility="public")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "New Ltd")
    assert "legal_name" not in svc.read_profile(world.org.id, "public", world.entity.id)["facts"]


# ── ECB-06 ────────────────────────────────────────────────────────────────────


def test_ecb06_stale_and_unconfirmed_facts_do_not_leave_and_reconfirming_restores(world):
    world.fact("legal_name", "Test Ltd", visibility="public")
    world.fact("company_number", "123", visibility="shared")
    old = utcnow() - timedelta(days=31)
    ProfileFact.query.filter_by(organization_id=world.org.id).update({"confirmed_at": old})

    for scope in ("public", "shared"):
        assert svc.read_profile(world.org.id, scope, world.entity.id)["facts"] == {}
    assert all(f["stale"] for f in svc.read_admin(world.org.id, world.entity.id)["facts"])

    svc.confirm_fact(world.org.id, world.as_admin, world.entity.id, "legal_name")
    assert svc.read_profile(world.org.id, "public", world.entity.id)["facts"] == {"legal_name": "Test Ltd"}


def test_ecb06_missing_timestamp_is_stale_and_window_is_configurable(world):
    world.fact("legal_name", "Test Ltd", visibility="public")
    ProfileFact.query.filter_by(organization_id=world.org.id).update({"confirmed_at": None})
    assert svc.read_profile(world.org.id, "public", world.entity.id)["facts"] == {}

    svc.confirm_fact(world.org.id, world.as_admin, world.entity.id, "legal_name")
    ProfileFact.query.filter_by(organization_id=world.org.id).update({"confirmed_at": utcnow() - timedelta(days=45)})
    world.entity.stale_after_days = 60
    assert svc.read_profile(world.org.id, "public", world.entity.id)["facts"] == {"legal_name": "Test Ltd"}


# ── ECB-20 ────────────────────────────────────────────────────────────────────


def test_ecb20_manual_edit_and_assistant_approval_are_both_audited(world):
    world.fact("legal_name", "Test Ltd")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "Test Limited")
    assistant = svc.Actor(world.admin.id, True, True, kind="assistant")
    svc.set_fact(world.org.id, assistant, world.entity.id, "legal_name", "Test Ltd.")

    edits = [a for a in svc.list_audit(world.org.id, world.entity.id)
             if a.subject_key == "legal_name" and a.action == "update"]
    assert [(a.actor_kind, a.old_value, a.new_value) for a in edits] == [
        ("user", "Test Ltd", "Test Limited"),
        ("assistant", "Test Limited", "Test Ltd."),
    ]
    assert all(a.actor_user_id == world.admin.id and a.occurred_at for a in edits)


def test_ecb20_visibility_changes_are_audited(world):
    world.fact("legal_name", "Test Ltd", visibility="public")
    change = [a for a in svc.list_audit(world.org.id) if a.action == "visibility"]
    assert [(a.old_value, a.new_value) for a in change] == [("private", "public")]


# ── ECB-21 ────────────────────────────────────────────────────────────────────


def test_ecb21_org_b_cannot_reach_org_a(db_session, make_org, client, login_as):
    a, b = World(db_session, make_org, "a"), World(db_session, make_org, "b")
    a.fact("legal_name", "A Ltd", visibility="public")
    b.fact("legal_name", "B Ltd", visibility="public")

    assert [e.id for e in svc.list_entities(b.org.id)] == [b.entity.id]
    with pytest.raises(svc.NotFound):
        svc.read_profile(b.org.id, "public", a.entity.id)
    with pytest.raises(svc.NotFound):
        svc.set_fact(b.org.id, b.as_admin, a.entity.id, "legal_name", "hijack")
    assert svc.read_profile(b.org.id, "public")["facts"] == {"legal_name": "B Ltd"}

    db_session.commit()
    login_as(client, b.admin)
    assert client.get(f"/company-profile/api/entities/{a.entity.id}/profile").status_code == 404
    login_as(client, b.admin)
    ids = [e["id"] for e in client.get("/company-profile/api/entities").get_json()]
    assert ids == [b.entity.id]


def test_console_page_renders_the_catalogue_but_no_personal_fields(world, client, login_as, db_session):
    db_session.commit()
    login_as(client, world.architect)
    response = client.get("/company-profile/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Company number" in page and "Core business information" in page
    assert "Connected person" not in page.split('id="cp-labels"')[0]
    anonymous = client.application.test_client()
    assert anonymous.get("/company-profile/").status_code in (301, 302, 401)


# ── ECB-30 ────────────────────────────────────────────────────────────────────


def test_ecb30_each_read_is_bound_to_one_legal_entity(world, db_session):
    uk = world.entity
    ng = svc.create_entity(world.org.id, world.as_admin, "Test Nigeria Ltd", "NG", "RC999")
    world.fact("legal_name", "Test Ltd", visibility="public", entity=uk)
    world.fact("legal_name", "Test Nigeria Ltd", visibility="public", entity=ng)
    world.fact("duns_number", "UK-DUNS", visibility="public", entity=uk)

    uk_read = svc.read_profile(world.org.id, "shared", uk.id)
    ng_read = svc.read_profile(world.org.id, "shared", ng.id)
    assert uk_read["facts"] == {"legal_name": "Test Ltd", "duns_number": "UK-DUNS"}
    assert ng_read["facts"] == {"legal_name": "Test Nigeria Ltd"}

    with pytest.raises(svc.EntityRequired) as raised:
        svc.read_profile(world.org.id, "shared")
    assert raised.value.entity_ids == [uk.id, ng.id]


# ── ECB-31 ────────────────────────────────────────────────────────────────────


def test_ecb31_only_org_admin_promotes_publishes_or_erases(world):
    world.fact("legal_name", "Test Ltd")
    for actor in (world.as_architect, world.as_viewer):
        with pytest.raises(svc.PermissionDenied):
            svc.set_fact_visibility(world.org.id, actor, world.entity.id, "legal_name", "public")
        with pytest.raises(svc.PermissionDenied):
            svc.erase_person(world.org.id, actor, world.entity.id, "p1")
        with pytest.raises(svc.PermissionDenied):
            svc.delete_entity(world.org.id, actor, world.entity.id)
    svc.set_fact_visibility(world.org.id, world.as_admin, world.entity.id, "legal_name", "public")


def test_ecb31_viewer_cannot_edit_and_architect_can_edit_privately(world):
    with pytest.raises(svc.PermissionDenied):
        svc.set_fact(world.org.id, world.as_viewer, world.entity.id, "legal_name", "x")
    svc.set_fact(world.org.id, world.as_architect, world.entity.id, "legal_name", "x")
    svc.set_fact_visibility(world.org.id, world.as_architect, world.entity.id, "legal_name", "internal")


def test_ecb31_http_roles_get_403_and_admin_succeeds(world, client, login_as, db_session):
    world.fact("legal_name", "Test Ltd")
    db_session.commit()
    url = f"/company-profile/api/entities/{world.entity.id}/facts/legal_name/visibility"

    login_as(client, world.viewer)
    headers = _csrf_headers(client)
    for user in (world.viewer, world.architect):
        login_as(client, user)
        assert client.put(url, json={"visibility": "public"}, headers=headers).status_code == 403
        login_as(client, user)
        assert client.post(
            f"/company-profile/api/entities/{world.entity.id}/people/p1/erase", json={}, headers=headers
        ).status_code == 403
        login_as(client, user)
        assert client.get("/company-profile/api/audit").status_code == 403

    login_as(client, world.admin)
    assert client.put(url, json={"visibility": "public"}, headers=headers).status_code == 200


# ── ECB-32 ────────────────────────────────────────────────────────────────────


def test_ecb32_erasure_removes_live_values_and_redacts_audit_rows(world):
    world.fact("director", json.dumps({"name": "Jane Doe"}), visibility="public", person_ref="jane")
    world.fact("person_address", "1 Private Lane", person_ref="jane")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "person_address", "2 Private Lane", person_ref="jane")
    world.fact("legal_name", "Test Ltd")

    result = svc.erase_person(world.org.id, world.as_admin, world.entity.id, "jane")
    assert result["facts_deleted"] == 2

    assert ProfileFact.query.filter_by(organization_id=world.org.id, person_ref="jane").count() == 0
    for scope in ("public", "shared"):
        assert svc.read_profile(world.org.id, scope, world.entity.id)["people"] == {}

    rows = ProfileAuditLog.query.filter_by(organization_id=world.org.id, person_ref="jane").all()
    assert rows, "audit rows must survive erasure"
    dump = json.dumps([[r.old_value, r.new_value] for r in rows])
    assert "Jane" not in dump and "Private Lane" not in dump
    assert REDACTED in dump
    assert all(r.action and r.occurred_at for r in rows)
    assert ProfileAuditLog.query.filter_by(organization_id=world.org.id, action="erase").count() == 1
    # non-personal audit rows are untouched
    assert any(a.new_value == "Test Ltd" for a in svc.list_audit(world.org.id))


# ── RL-39: failure behaviour ──────────────────────────────────────────────────


def test_rl39_unknown_entity_and_empty_organisation_fail_closed(world, db_session, make_org):
    with pytest.raises(svc.NotFound):
        svc.read_profile(world.org.id, "public", 99999999)
    empty = make_org("empty")
    with pytest.raises(svc.NotFound):
        svc.read_profile(empty.id, "public")


def test_rl39_confirming_without_a_source_is_refused(world):
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "Test Ltd")
    with pytest.raises(svc.ValidationFailed):
        svc.confirm_fact(world.org.id, world.as_admin, world.entity.id, "legal_name")


def test_rl39_a_failed_write_rolls_back_over_http(world, client, login_as, db_session):
    db_session.commit()
    login_as(client, world.admin)
    headers = _csrf_headers(client)
    login_as(client, world.admin)
    response = client.put(
        f"/company-profile/api/entities/{world.entity.id}/facts/vat_status",
        json={"value": {"status": "registered"}}, headers=headers,
    )
    assert response.status_code == 422
    assert ProfileFact.query.filter_by(organization_id=world.org.id, key="vat_status").count() == 0


# ── review follow-ups on PR #978 ──────────────────────────────────────────────


def test_architect_cannot_republish_an_edit_to_a_public_fact(world):
    world.fact("legal_name", "Test Ltd", visibility="public")
    with pytest.raises(svc.PermissionDenied):
        svc.set_fact(
            world.org.id, world.as_architect, world.entity.id, "legal_name", "Other Ltd",
            source="own say-so", confirm=True,
        )
    assert svc.read_profile(world.org.id, "public", world.entity.id)["facts"] == {"legal_name": "Test Ltd"}
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "New Ltd", source="Companies House", confirm=True)
    svc.set_fact(world.org.id, world.as_architect, world.entity.id, "trading_address", "T", source="own", confirm=True)


def test_architect_cannot_reconfirm_a_public_fact(world):
    world.fact("legal_name", "Test Ltd", visibility="public")
    svc.set_fact(world.org.id, world.as_admin, world.entity.id, "legal_name", "Edited Ltd")
    with pytest.raises(svc.PermissionDenied):
        svc.confirm_fact(world.org.id, world.as_architect, world.entity.id, "legal_name")
    assert svc.read_profile(world.org.id, "public", world.entity.id)["facts"] == {}


def test_deleting_an_entity_redacts_personal_audit_values(world):
    world.fact("person_address", "1 Private Lane", person_ref="jane")
    svc.delete_entity(world.org.id, world.as_admin, world.entity.id)
    rows = ProfileAuditLog.query.filter_by(organization_id=world.org.id, person_ref="jane").all()
    assert rows
    assert "Private Lane" not in json.dumps([[r.old_value, r.new_value] for r in rows])


def test_malformed_input_is_rejected_not_a_server_error(world):
    for bad in ("many", [], {}, -1, 0):
        with pytest.raises(svc.ValidationFailed):
            svc.create_entity(world.org.id, world.as_admin, "X Ltd", stale_after_days=bad)
    with pytest.raises(svc.ValidationFailed):
        svc.create_entity(world.org.id, world.as_admin, ["not", "text"])
    with pytest.raises(svc.ValidationFailed):
        svc.add_insurance(world.org.id, world.as_admin, world.entity.id, "public_liability", "Acme", indemnity_limit="NaN")


def test_viewer_cannot_read_the_owner_view_over_http(world, client, login_as, db_session):
    world.fact("legal_name", "Test Ltd")
    db_session.commit()
    profile_url = f"/company-profile/api/entities/{world.entity.id}/profile"
    login_as(client, world.viewer)
    assert client.get(profile_url).status_code == 403
    login_as(client, world.viewer)
    assert client.get("/company-profile/api/preview?scope=shared").status_code == 403
    login_as(client, world.architect)
    assert client.get(profile_url).status_code == 200
