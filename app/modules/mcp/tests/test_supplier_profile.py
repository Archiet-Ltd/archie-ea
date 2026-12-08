"""ECB-04, ECB-18, ECB-31: the get_supplier_profile connector tool and the
owner-consented ``mcp:read:shared`` scope.

The tool is fail-closed: only a bearer token that carries the shared scope and
belongs to a current Org admin reads shared facts. Private facts never leave.
"""

from __future__ import annotations

import json

import pytest
from flask import current_app

from app.modules.company_profile.services import profile_service as svc
from app.modules.company_profile.tests.test_company_profile import World
from app.modules.mcp.tests.test_scope_enforcement import _mcp_call, _mint_token_with_scope

pytestmark = pytest.mark.usefixtures("db_session")


@pytest.fixture
def world(db_session, make_org):
    w = World(db_session, make_org, "mcp")
    w.fact("legal_name", "Test Ltd mcp", visibility="public")
    w.fact("turnover_band", "100k-500k", visibility="shared")
    w.fact("company_number", "12345678", visibility="private")
    return w


def _read(client, token, **arguments):
    status, body = _mcp_call(client, token, "get_supplier_profile", arguments)
    assert status == 200, body
    return json.loads(body["result"]["content"][0]["text"])


def test_read_scope_alone_returns_public_facts_only(client, world):
    token = _mint_token_with_scope(current_app, world.admin, world.org, "mcp:read")
    data = _read(client, token)["data"]
    assert data["scope"] == "public"
    assert data["facts"] == {"legal_name": "Test Ltd mcp"}


def test_shared_scope_from_an_org_admin_returns_shared_and_public_never_private(client, world):
    token = _mint_token_with_scope(current_app, world.admin, world.org, "mcp:read mcp:read:shared")
    data = _read(client, token)["data"]
    assert data["scope"] == "shared"
    assert data["facts"] == {"legal_name": "Test Ltd mcp", "turnover_band": "100k-500k"}
    assert data["fetched_at"]


def test_shared_scope_on_a_token_of_a_non_admin_is_downgraded_to_public(client, world):
    token = _mint_token_with_scope(current_app, world.viewer, world.org, "mcp:read mcp:read:shared")
    data = _read(client, token)["data"]
    assert data["scope"] == "public"
    assert "turnover_band" not in data["facts"]


def test_several_entities_need_an_explicit_choice_and_list_ids_only(client, db_session, world):
    second = svc.create_entity(world.org.id, world.as_admin, "Second Ltd", "NG", "RC99")
    db_session.flush()
    token = _mint_token_with_scope(current_app, world.admin, world.org, "mcp:read")

    refused = _read(client, token)
    assert refused["success"] is False
    assert refused["error"]["code"] == "entity_required"
    assert set(refused["error"]["legal_entity_ids"]) == {world.entity.id, second.id}
    assert "Second Ltd" not in json.dumps(refused)

    chosen = _read(client, token, legal_entity_id=second.id)
    assert chosen["success"] is True and chosen["data"]["facts"] == {}


def test_another_organisations_entity_is_not_found(client, db_session, make_org, world):
    other = World(db_session, make_org, "other")
    token = _mint_token_with_scope(current_app, world.admin, world.org, "mcp:read mcp:read:shared")
    result = _read(client, token, legal_entity_id=other.entity.id)
    assert result["success"] is False
    assert result["error"]["code"] == "not_found"


def test_a_non_integer_entity_id_is_refused(client, world):
    token = _mint_token_with_scope(current_app, world.admin, world.org, "mcp:read")
    assert _read(client, token, legal_entity_id="1 OR 1=1")["error"]["code"] == "invalid_parameter"


def test_consent_grants_the_shared_scope_to_an_org_admin_only(db_session, world):
    from app.modules.oauth_provider.routes import _filter_granted_scopes

    requested = "mcp:read:shared"
    assert _filter_granted_scopes(requested, world.admin) == ["mcp:read", "mcp:read:shared"]
    assert _filter_granted_scopes(requested, world.architect) == ["mcp:read"]
    assert _filter_granted_scopes(requested, world.viewer) == ["mcp:read"]
