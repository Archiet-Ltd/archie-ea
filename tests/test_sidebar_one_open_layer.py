"""The sidebar draws at most one model layer open, whatever the remembered choices say.

A person's remembered sidebar choices can hold several layers as open (a cookie written before the
one-layer rule, or edited by hand). The page script closes the other layers on a press; these tests pin
the server's half: ``sidebar_for`` never hands the template two open layers, keeps the layer that holds
the page when there is one, and leaves the Work group's items alone.
"""

from __future__ import annotations

import pytest

from app.models.user import ROLE_PLATFORM_ADMIN
from app.navigation import registry
from tests.test_sidebar_budgets import _Person

pytestmark = pytest.mark.usefixtures("db_session")


@pytest.fixture
def ctx(app):
    with app.test_request_context("/dashboard/overview"):
        from flask import g

        g.current_org_id = None
        yield


def _open_layers(nav):
    return [item.key for item in nav["model"] if item.open and item.key.startswith("layer_")]


def test_two_remembered_open_layers_are_drawn_as_one(ctx):
    person = _Person(ROLE_PLATFORM_ADMIN, admin=True)
    nav = registry.sidebar_for(person, "dashboard.overview", None,
                               {"layer_strategy": True, "layer_business": True, "layer_technology": True})
    assert _open_layers(nav) == ["layer_strategy"]


def test_the_layer_holding_the_page_is_the_one_kept(ctx):
    person = _Person(ROLE_PLATFORM_ADMIN, admin=True)
    nav = registry.sidebar_for(person, "archimate_crud.list_elements",
                               {"layer": "business", "element_type": "BusinessRole"},
                               {"layer_strategy": True, "layer_business": True})
    assert _open_layers(nav) == ["layer_business"]


def test_one_remembered_open_layer_stays_open(ctx):
    person = _Person(ROLE_PLATFORM_ADMIN, admin=True)
    nav = registry.sidebar_for(person, "dashboard.overview", None, {"layer_motivation": True})
    assert _open_layers(nav) == ["layer_motivation"]


def test_work_items_are_not_limited_to_one(ctx):
    person = _Person(ROLE_PLATFORM_ADMIN, admin=True)
    nav = registry.sidebar_for(person, "dashboard.overview", None,
                               {"systems": True, "changes": True, "layer_strategy": True, "layer_other": True})
    assert {item.key for item in nav["work"] if item.open} == {"systems", "changes"}
    assert _open_layers(nav) == ["layer_strategy"]
