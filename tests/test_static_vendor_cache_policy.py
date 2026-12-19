"""Hash-pinned vendor libraries must not be revalidated on every navigation.

The templates load /static/vendor/*.js with an un-versioned URL and an
integrity="sha384-..." attribute. When Flask answered those with
`max-age=0, must-revalidate`, each navigation sent a conditional request and got
a 304. WebKit reports a revalidated script that carries an integrity attribute as
"Failed integrity metadata check. Content length: (no content)", which failed the
WebKit browser-compatibility journeys on a console that must stay clean.

Other un-versioned static files keep revalidating, because they can change in
place on deploy.
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="module")
def client():
    os.environ.setdefault("FLASK_CONFIG", "testing")
    os.environ.setdefault("SECRET_KEY", "test-only-not-secret")
    from app import create_app

    application = create_app("testing")
    application.config["TESTING"] = True
    return application.test_client()


def test_vendor_library_is_reused_without_a_conditional_request(client):
    response = client.get("/static/vendor/purify.min.js")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=3600"


def test_vendor_library_is_still_served_unchanged(client):
    with open("app/static/vendor/purify.min.js", "rb") as handle:
        on_disk = handle.read()

    assert client.get("/static/vendor/purify.min.js").data == on_disk


def test_versioned_vendor_url_keeps_the_immutable_lifetime(client):
    response = client.get("/static/vendor/purify.min.js?v=abc123")

    assert response.headers["Cache-Control"] == "public, max-age=31536000, immutable"


def test_other_unversioned_static_files_still_revalidate(client):
    response = client.get("/static/css/app.css")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=0, must-revalidate"
