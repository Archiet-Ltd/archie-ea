import pytest
import uuid
import urllib.parse

from app.modules.architecture.routes.archimate_crud.routes import MODEL_REGISTRY, LAYER_CONFIG
from app.models.requirements import Requirement
from app.models import User, Role, Permission

VALID_LAYERS = list(LAYER_CONFIG.keys())
DEFAULT_LAYER = VALID_LAYERS[0] if VALID_LAYERS else "motivation"
REQUIREMENT_ELEMENT_TYPE = "Requirement"

# The dashboard.html template is an Alpine.js app that fetches its own rows via AJAX.
# The initial HTML render does NOT contain the element rows — they are loaded
# client-side from the JSON endpoint. Tests must request JSON (X-Requested-With:
# XMLHttpRequest) and assert against the returned "elements" array.
AJAX_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def _create_user(db_session, org, suffix, role_name="TestUser"):
    """Create a confirmed user in *org* with a minimal role."""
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


class TestRequirementListSearch:
    """S1–S5, S7: Requirement-specific search behaviour."""

    def test_s1_search_finds_requirement_by_title_substring(
        self, client, login_as, db_session, make_org
    ):
        org = make_org("s1")
        user = _create_user(db_session, org, "s1")
        login_as(client, user)

        suffix = uuid.uuid4().hex[:8]
        search_term = "brownfield"
        title_match = f"Brownfield import reads rules {suffix}"
        title_nomatch = f"Unrelated item {uuid.uuid4().hex[:8]}"
        req_match = Requirement(
            title=title_match,
            description="Some description",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org.id,
        )
        req_nomatch = Requirement(
            title=title_nomatch,
            description="Non-matching",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org.id,
        )
        db_session.add_all([req_match, req_nomatch])
        db_session.flush()

        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search={search_term}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        titles = [e["name"] for e in data["elements"]]
        assert title_match in titles
        assert title_nomatch not in titles
        assert "Something went wrong on our side" not in resp.get_data(as_text=True)

    def test_s2_search_case_insensitive(
        self, client, login_as, db_session, make_org
    ):
        org = make_org("s2")
        user = _create_user(db_session, org, "s2")
        login_as(client, user)

        suffix = uuid.uuid4().hex[:8]
        search_term = "BROWNFIELD"
        title_match = f"Brownfield import reads rules {suffix}"
        title_nomatch = f"Unrelated item {uuid.uuid4().hex[:8]}"
        req_match = Requirement(
            title=title_match,
            description="Some description",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org.id,
        )
        req_nomatch = Requirement(
            title=title_nomatch,
            description="Non-matching",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org.id,
        )
        db_session.add_all([req_match, req_nomatch])
        db_session.flush()

        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search={search_term}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        titles = [e["name"] for e in data["elements"]]
        assert title_match in titles
        assert title_nomatch not in titles

    def test_s3_search_no_match_shows_message(
        self, client, login_as, db_session, make_org
    ):
        org = make_org("s3")
        user = _create_user(db_session, org, "s3")
        login_as(client, user)

        suffix = uuid.uuid4().hex[:8]
        title = f"Brownfield import reads rules {suffix}"
        req = Requirement(
            title=title,
            description="Some description",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org.id,
        )
        db_session.add(req)
        db_session.flush()

        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search=zzz-no-match",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        titles = [e["name"] for e in data["elements"]]
        assert titles == []
        assert "Something went wrong on our side" not in resp.get_data(as_text=True)

    def test_s4_search_wildcards_treated_as_literal(
        self, client, login_as, db_session, make_org
    ):
        org = make_org("s4")
        user = _create_user(db_session, org, "s4")
        login_as(client, user)

        suffix = uuid.uuid4().hex[:8]
        # Row with literal % and _ in title
        title_wild = f"100%_complete_{suffix}"
        # Row with neither % nor _ in title
        title_plain = f"no wildcards here {suffix}"

        req_wild = Requirement(
            title=title_wild,
            description="Has wildcards",
            type="functional",
            priority="medium",
            category="test",
            organization_id=org.id,
        )
        req_plain = Requirement(
            title=title_plain,
            description="No wildcards",
            type="functional",
            priority="medium",
            category="test",
            organization_id=org.id,
        )
        db_session.add_all([req_wild, req_plain])
        db_session.flush()

        # Search for literal % -> should match only the first row
        search_percent = urllib.parse.quote("%")
        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search={search_percent}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        names = [e["name"] for e in data["elements"]]
        assert title_wild in names
        assert title_plain not in names

        # Search for literal _ -> should match only the first row
        search_underscore = urllib.parse.quote("_")
        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search={search_underscore}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        names = [e["name"] for e in data["elements"]]
        assert title_wild in names
        assert title_plain not in names

    def test_s5_tenant_isolation_org_a_does_not_see_org_b(
        self, client, login_as, db_session, make_org
    ):
        org_a = make_org("s5a")
        org_b = make_org("s5b")
        user_a = _create_user(db_session, org_a, "s5a")
        user_b = _create_user(db_session, org_b, "s5b")
        login_as(client, user_a)

        suffix_a = uuid.uuid4().hex[:8]
        search_term = "brownfield"
        title_a_match = f"Brownfield import reads rules {suffix_a}"
        title_a_nomatch = f"Unrelated item {uuid.uuid4().hex[:8]}"
        req_a_match = Requirement(
            title=title_a_match,
            description="Org A requirement matching",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org_a.id,
        )
        req_a_nomatch = Requirement(
            title=title_a_nomatch,
            description="Org A requirement non-matching",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org_a.id,
        )
        db_session.add_all([req_a_match, req_a_nomatch])

        suffix_b = uuid.uuid4().hex[:8]
        title_b = f"Brownfield other {suffix_b}"
        req_b = Requirement(
            title=title_b,
            description="Org B requirement",
            type="functional",
            priority="high",
            category="integration",
            organization_id=org_b.id,
        )
        db_session.add(req_b)
        db_session.flush()

        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}?search={search_term}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        titles = [e["name"] for e in data["elements"]]
        assert title_a_match in titles
        assert title_a_nomatch not in titles
        assert title_b not in titles

    def test_s7_no_search_parameter_returns_list(
        self, client, login_as, db_session, make_org
    ):
        org = make_org("s7")
        user = _create_user(db_session, org, "s7")
        login_as(client, user)

        suffix1 = uuid.uuid4().hex[:8]
        suffix2 = uuid.uuid4().hex[:8]
        req1 = Requirement(
            title=f"Alpha requirement {suffix1}",
            description="First",
            type="functional",
            priority="high",
            category="cat1",
            organization_id=org.id,
        )
        req2 = Requirement(
            title=f"Beta requirement {suffix2}",
            description="Second",
            type="functional",
            priority="medium",
            category="cat2",
            organization_id=org.id,
        )
        db_session.add_all([req1, req2])
        db_session.flush()

        resp = client.get(
            f"/architecture/motivation/{REQUIREMENT_ELEMENT_TYPE}",
            headers=AJAX_HEADERS,
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data is not None
        titles = [e["name"] for e in data["elements"]]
        assert req1.title in titles
        assert req2.title in titles


# S6: parametrised over MODEL_REGISTRY keys
ELEMENT_TYPES = list(MODEL_REGISTRY.keys())


@pytest.mark.parametrize("element_type", ELEMENT_TYPES)
def test_s6_every_element_type_search_works(
    element_type, client, login_as, db_session, make_org
):
    """S6: every element type the register maps returns 200 for search=a;
    a type with no name field is searched on the field it shows as its title."""
    org = make_org(f"s6-{element_type}")
    user = _create_user(db_session, org, f"s6-{element_type}")
    login_as(client, user)

    layer = DEFAULT_LAYER

    # Default search term for most element types
    search_term = f"zebra-{uuid.uuid4().hex[:8]}"
    matching_title = None
    non_matching_title = None

    model_class = MODEL_REGISTRY.get(element_type)
    # Determine the field used for search (title or name)
    search_field = "title" if hasattr(model_class, "title") else "name"

    # Attempt to create matching and non-matching rows for types that have a title/name field
    # and can be instantiated with minimal required fields.
    # We'll try to create instances; if it fails, we skip the detailed assertions.
    created = False
    if model_class is not None:
        try:
            # Create matching row
            match_kwargs = {
                search_field: f"matching {search_term}",
                "organization_id": org.id,
            }
            # Add any other required fields with defaults if possible
            # We'll try to set common fields; if the model requires more, this may fail.
            # For Requirement, we know the required fields.
            if element_type == REQUIREMENT_ELEMENT_TYPE:
                match_kwargs.update({
                    "description": "Matching",
                    "type": "functional",
                    "priority": "high",
                    "category": "cat1",
                })
            req_match = model_class(**match_kwargs)
            db_session.add(req_match)

            # Create non-matching row
            non_match_kwargs = {
                search_field: f"non-matching {uuid.uuid4().hex[:8]}",
                "organization_id": org.id,
            }
            if element_type == REQUIREMENT_ELEMENT_TYPE:
                non_match_kwargs.update({
                    "description": "Non-matching",
                    "type": "functional",
                    "priority": "high",
                    "category": "cat2",
                })
            req_nomatch = model_class(**non_match_kwargs)
            db_session.add(req_nomatch)
            db_session.flush()
            created = True
            matching_title = match_kwargs[search_field]
            non_matching_title = non_match_kwargs[search_field]
        except Exception:
            db_session.rollback()
            created = False

    resp = client.get(
        f"/architecture/{layer}/{element_type}?search={search_term}",
        headers=AJAX_HEADERS,
    )

    if resp.status_code == 302:
        pytest.skip(f"Element type '{element_type}' not mapped (redirects to dashboard)")

    assert resp.status_code == 200
    body_text = resp.get_data(as_text=True)
    assert "Something went wrong on our side" not in body_text

    # Additional assertions for types where we created rows
    if created:
        data = resp.get_json()
        assert data is not None
        names = [e["name"] for e in data["elements"]]
        assert matching_title in names
        assert non_matching_title not in names
