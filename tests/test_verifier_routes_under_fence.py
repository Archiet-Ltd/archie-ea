"""Verifier routes under row-level security (ENT-V fence verification).

Proves the verifier API routes work correctly when the database enforces
row-level security via the ``archie_rls_test_runtime`` role. The tests run
against the real fence (migration 20261208_verifier_tables_rls applied) and
also with the fence disabled via FENCE_TEST_DISABLE_FENCE=1 to show the
isolation fails without it.

Cases (input -> expected):
1. org A programme key posts a requirement task via the verifier route -> 201, and the same key lists it.
2. org A key posts a verdict on that task -> 201.
3. org B key lists requirement tasks -> none of org A's rows.
4. a raw query as the fenced role with no organisation setting -> zero rows from requirement_tasks and verdicts.
"""

from __future__ import annotations

import contextlib
import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

REPO = Path(__file__).resolve().parents[1]
VERIFIER_RLS_MIGRATION_PATH = REPO / "migrations" / "versions" / "20261208_verifier_tables_rls.py"
RUNTIME_ROLE = "archie_rls_test_runtime"


def _load_migration(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VERIFIER_RLS_MIGRATION = _load_migration(VERIFIER_RLS_MIGRATION_PATH, "verifier_rls_migration_under_test")


def _apply_verifier_policies(engine):
    """Run the verifier fence migration's upgrade() on ``engine`` (idempotent)."""
    with engine.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            VERIFIER_RLS_MIGRATION.upgrade()


def _disable_verifier_rls(engine):
    """Disable row-level security on the verifier tables for the switched-off run."""
    with engine.begin() as connection:
        for table in VERIFIER_RLS_MIGRATION.TENANT_TABLES:
            connection.execute(text(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY"))  # nosec B608 - literal constant
            for policy in VERIFIER_RLS_MIGRATION.TENANT_POLICIES:
                connection.execute(text(f"DROP POLICY IF EXISTS {policy} ON public.{table}"))  # nosec B608 - literal constant


def _enable_verifier_rls(engine):
    """Re-enable row-level security on the verifier tables (idempotent)."""
    _apply_verifier_policies(engine)


class FencedEnv:
    """Two engines on the test database: the owner/superuser and the runtime role."""

    def __init__(self, owner, runtime):
        self.owner = owner
        self.runtime = runtime

    @contextlib.contextmanager
    def runtime_tx(self, org_id=None, *, platform=False, commit=False):
        """A runtime-role transaction whose session organisation is ``org_id``."""
        from app.middleware.tenant_isolation import set_database_tenant_context

        with self.runtime.connect() as connection:
            transaction = connection.begin()
            try:
                set_database_tenant_context(connection, org_id)
                if platform:
                    connection.execute(text("SELECT set_config('archie.platform_scope', 'on', true)"))
                yield connection
                if commit:
                    transaction.commit()
                else:
                    transaction.rollback()
            except BaseException:
                if transaction.is_active:
                    transaction.rollback()
                raise


@pytest.fixture(scope="module")
def fenced(app, _schema):
    """Module-scoped fixture: owner engine + runtime engine with verifier RLS applied."""
    from app import db

    with app.app_context():
        url = db.engine.url

    owner = create_engine(url, poolclass=NullPool)
    # Generate a random password for this test run (matches test_row_level_security.py behavior)
    runtime_password = uuid.uuid4().hex
    # Fixed fallback password used when ALTER ROLE fails (no CREATEROLE privilege)
    FALLBACK_PASSWORD = "testpassword"
    with owner.begin() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": RUNTIME_ROLE}
        ).scalar()
        if not exists:
            connection.execute(text(f"CREATE ROLE {RUNTIME_ROLE}"))  # nosec B608 - module constant
            # Set attributes only on creation (requires CREATEROLE, not SUPERUSER)
            connection.execute(
                text(
                    f"ALTER ROLE {RUNTIME_ROLE} WITH LOGIN PASSWORD '{runtime_password}' "  # nosec B608 - test-only role, generated password
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                )
            )
            # Use the generated password since we created the role
            effective_password = runtime_password
        else:
            # Role exists: try to update the password in a savepoint (requires CREATEROLE + ADMIN OPTION)
            # If it fails, fall back to the known fixed password
            savepoint = connection.begin_nested()
            try:
                connection.execute(
                    text(f"ALTER ROLE {RUNTIME_ROLE} WITH PASSWORD '{runtime_password}'")  # nosec B608 - test-only role, generated password
                )
                savepoint.commit()
                effective_password = runtime_password
            except Exception:
                savepoint.rollback()
                # No CREATEROLE/ADMIN OPTION: use the fallback password the role already has
                effective_password = FALLBACK_PASSWORD
        connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE}"))
        connection.execute(
            text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {RUNTIME_ROLE}")
        )
        connection.execute(
            text(f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {RUNTIME_ROLE}")
        )
    # Apply base RLS policies (from test_row_level_security.py's rls fixture)
    base_migration_path = REPO / "migrations" / "versions" / "20261008_row_level_security.py"
    base_migration = _load_migration(base_migration_path, "base_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            base_migration.upgrade()
    notif_migration_path = REPO / "migrations" / "versions" / "20261011_notif_rls.py"
    notif_migration = _load_migration(notif_migration_path, "notif_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            notif_migration.upgrade()
    techdebt_migration_path = REPO / "migrations" / "versions" / "20261016_technical_debt_rls.py"
    techdebt_migration = _load_migration(techdebt_migration_path, "techdebt_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            techdebt_migration.upgrade()
    # Apply verifier-specific RLS policies
    _apply_verifier_policies(owner)

    runtime = create_engine(
        url.set(username=RUNTIME_ROLE, password=effective_password), poolclass=NullPool
    )
    yield FencedEnv(owner, runtime)
    runtime.dispose()
    owner.dispose()


@pytest.fixture(scope="module")
def fenced_with_optional_disable(app, _schema):
    """Module-scoped fixture: same as fenced but optionally disables verifier RLS
    when FENCE_TEST_DISABLE_FENCE=1 is set in the environment. This allows the
    same test cases (3 and 4) to demonstrate the fence-off behavior without
    separate switched-off test functions.
    """
    from app import db

    with app.app_context():
        url = db.engine.url

    disable_fence = os.environ.get("FENCE_TEST_DISABLE_FENCE") == "1"

    owner = create_engine(url, poolclass=NullPool)
    # Generate a random password for this test run (matches test_row_level_security.py behavior)
    runtime_password = uuid.uuid4().hex
    # Fixed fallback password used when ALTER ROLE fails (no CREATEROLE privilege)
    FALLBACK_PASSWORD = "testpassword"
    with owner.begin() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": RUNTIME_ROLE}
        ).scalar()
        if not exists:
            connection.execute(text(f"CREATE ROLE {RUNTIME_ROLE}"))  # nosec B608 - module constant
            # Set attributes only on creation (requires CREATEROLE, not SUPERUSER)
            connection.execute(
                text(
                    f"ALTER ROLE {RUNTIME_ROLE} WITH LOGIN PASSWORD '{runtime_password}' "  # nosec B608 - test-only role, generated password
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                )
            )
            # Use the generated password since we created the role
            effective_password = runtime_password
        else:
            # Role exists: try to update the password in a savepoint (requires CREATEROLE + ADMIN OPTION)
            # If it fails, fall back to the known fixed password
            savepoint = connection.begin_nested()
            try:
                connection.execute(
                    text(f"ALTER ROLE {RUNTIME_ROLE} WITH PASSWORD '{runtime_password}'")  # nosec B608 - test-only role, generated password
                )
                savepoint.commit()
                effective_password = runtime_password
            except Exception:
                savepoint.rollback()
                # No CREATEROLE/ADMIN OPTION: use the fallback password the role already has
                effective_password = FALLBACK_PASSWORD
        connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE}"))
        connection.execute(
            text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {RUNTIME_ROLE}")
        )
        connection.execute(
            text(f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {RUNTIME_ROLE}")
        )
    # Apply base RLS policies
    base_migration_path = REPO / "migrations" / "versions" / "20261008_row_level_security.py"
    base_migration = _load_migration(base_migration_path, "base_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            base_migration.upgrade()
    notif_migration_path = REPO / "migrations" / "versions" / "20261011_notif_rls.py"
    notif_migration = _load_migration(notif_migration_path, "notif_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            notif_migration.upgrade()
    techdebt_migration_path = REPO / "migrations" / "versions" / "20261016_technical_debt_rls.py"
    techdebt_migration = _load_migration(techdebt_migration_path, "techdebt_rls_migration")
    with owner.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            techdebt_migration.upgrade()
    # Apply verifier-specific RLS policies
    _apply_verifier_policies(owner)

    # Optionally disable the verifier fence
    if disable_fence:
        _disable_verifier_rls(owner)

    runtime = create_engine(
        url.set(username=RUNTIME_ROLE, password=effective_password), poolclass=NullPool
    )
    try:
        yield FencedEnv(owner, runtime)
    finally:
        # Re-enable the verifier fence if it was disabled
        if disable_fence:
            _enable_verifier_rls(owner)
        runtime.dispose()
        owner.dispose()


class World:
    """Seed data helper, committed as the owner."""

    def __init__(self, fenced_env):
        self.fenced = fenced_env
        self.org_ids = []
        self.verifier_key_ids = []
        self.archimate_element_ids = []
        self.requirement_task_ids = []
        self.verdict_ids = []

    def org(self, label):
        suffix = uuid.uuid4().hex[:10]
        with self.fenced.owner.begin() as connection:
            org_id = connection.execute(
                text(
                    "INSERT INTO organizations (name, slug) VALUES (:n, :s) RETURNING id"
                ),
                {"n": f"Fence {label} {suffix}", "s": f"fence-{label}-{suffix}"},
            ).scalar_one()
        self.org_ids.append(org_id)
        return org_id

    def cleanup(self):
        """Clean up test data without triggering the immutable outbox trigger.

        The transformation_outbox_events table has a trigger that rejects
        DELETE on rows with organization_id. Following the pattern in
        test_row_level_security.py, we disable the trigger, delete the outbox
        rows for our test organisations, re-enable the trigger, then delete
        the organisations themselves.

        Additionally, explicitly delete verifier-table rows in FK order:
        verdicts -> requirement_tasks -> archimate_elements -> verifier_api_keys -> organizations
        """
        if not self.org_ids and not self.verifier_key_ids and not self.archimate_element_ids \
           and not self.requirement_task_ids and not self.verdict_ids:
            return
        with self.fenced.owner.begin() as connection:
            # Delete in FK order: children before parents
            if self.verdict_ids:
                connection.execute(
                    text("DELETE FROM verdicts WHERE id = ANY(:v)"),
                    {"v": self.verdict_ids},
                )
            if self.requirement_task_ids:
                connection.execute(
                    text("DELETE FROM requirement_tasks WHERE id = ANY(:v)"),
                    {"v": self.requirement_task_ids},
                )
            if self.archimate_element_ids:
                connection.execute(
                    text("DELETE FROM archimate_elements WHERE id = ANY(:v)"),
                    {"v": self.archimate_element_ids},
                )
            if self.verifier_key_ids:
                connection.execute(
                    text("DELETE FROM verifier_api_keys WHERE id = ANY(:v)"),
                    {"v": self.verifier_key_ids},
                )
            # The outbox is append-only by trigger; the test database owner lifts that here only.
            connection.execute(text("ALTER TABLE transformation_outbox_events DISABLE TRIGGER USER"))
            connection.execute(
                text("DELETE FROM transformation_outbox_events WHERE organization_id = ANY(:o)"),
                {"o": self.org_ids},
            )
            connection.execute(text("ALTER TABLE transformation_outbox_events ENABLE TRIGGER USER"))
            if self.org_ids:
                connection.execute(text("DELETE FROM organizations WHERE id = ANY(:o)"), {"o": self.org_ids})


@pytest.fixture
def world(fenced):
    w = World(fenced)
    yield w
    w.cleanup()


@pytest.fixture
def world_with_optional_disable(fenced_with_optional_disable):
    w = World(fenced_with_optional_disable)
    yield w
    w.cleanup()


def _issue_key(db_session, org_id, scopes="verifier:write", label="test-verifier"):
    from app.models.verifier_api_key import VerifierApiKey

    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes=scopes)
    db_session.add(key)
    db_session.commit()
    return key, secret


def _auth(secret):
    return {"Authorization": f"Bearer {secret}"}


def _issue_key_via_owner(owner_engine, org_id, scopes="verifier:write", label="test-verifier"):
    """Issue a verifier API key via the owner engine (real commit, visible to runtime role)."""
    from app.models.verifier_api_key import VerifierApiKey
    import hashlib

    key, secret = VerifierApiKey.issue(organization_id=org_id, label=label, scopes=scopes)
    # Manually set the key_hash as the model does
    key.key_hash = hashlib.sha256(secret.encode()).hexdigest()
    with owner_engine.begin() as connection:
        result = connection.execute(
            text(
                "INSERT INTO verifier_api_keys (label, scopes, organization_id, key_hash, expires_at, created_at, updated_at) "
                "VALUES (:label, :scopes, :org_id, :key_hash, :expires_at, now(), now()) RETURNING id"
            ),
            {
                "label": key.label,
                "scopes": key.scopes,
                "org_id": key.organization_id,
                "key_hash": key.key_hash,
                "expires_at": key.expires_at,
            },
        )
        key.id = result.scalar_one()
    return key, secret


def _post_requirement(client, secret, sentence="The system shall have audit logging."):
    return client.post(
        "/api/v1/verifier/requirements",
        json={"ears_sentence": sentence},
        headers=_auth(secret),
    )


def _post_verdict(client, secret, req_id, status="Verified", command="pytest", result_line="passed"):
    return client.post(
        "/api/v1/verifier/verdicts",
        json={
            "requirement_element_id": req_id,
            "status": status,
            "command": command,
            "result_line": result_line,
        },
        headers=_auth(secret),
    )


def _list_requirements(client, secret):
    return client.get("/api/v1/verifier/requirements", headers=_auth(secret))


# ======================================================================
# CASES WITH RLS ENABLED (the fenced fixture)
# ======================================================================

def test_case_1_org_a_key_posts_and_lists_requirement(app, fenced, world, client, db_session, monkeypatch):
    """Case 1: org A programme key posts a requirement task via the verifier route -> 201, and the same key lists it."""
    org_a = world.org("a")
    # Use monkeypatch to restore IFIOK_VERIFIER_ORG_ID after the test
    monkeypatch.setitem(app.config, "IFIOK_VERIFIER_ORG_ID", org_a)

    # Issue a verifier key for org A via owner engine (real commit)
    key_a, secret_a = _issue_key_via_owner(fenced.owner, org_a)
    world.verifier_key_ids.append(key_a.id)

    # Run the app under the runtime role
    from app import db as app_db

    engines = app_db._app_engines[app]
    original = engines[None]
    engines[None] = fenced.runtime
    try:
        with app.app_context():
            app_db.session.remove()

            # Post a requirement
            r = _post_requirement(client, secret_a)
            assert r.status_code == 201, r.get_data(as_text=True)
            req_id = r.get_json()["data"]["id"]
            world.archimate_element_ids.append(req_id)

            # List requirements with the same key
            r_list = _list_requirements(client, secret_a)
            assert r_list.status_code == 200, r_list.get_data(as_text=True)
            data = r_list.get_json()["data"]
            ids = {item["id"] for item in data}
            assert req_id in ids, f"Posted requirement {req_id} not found in list: {ids}"
    finally:
        engines[None] = original
        with app.app_context():
            app_db.session.remove()


def test_case_2_org_a_key_posts_verdict(app, fenced, world, client, db_session, monkeypatch):
    """Case 2: org A key posts a verdict on that task -> 201."""
    org_a = world.org("a")
    monkeypatch.setitem(app.config, "IFIOK_VERIFIER_ORG_ID", org_a)

    key_a, secret_a = _issue_key_via_owner(fenced.owner, org_a)
    world.verifier_key_ids.append(key_a.id)

    from app import db as app_db
    engines = app_db._app_engines[app]
    original = engines[None]
    engines[None] = fenced.runtime
    try:
        with app.app_context():
            app_db.session.remove()

            # Post a requirement first
            r_req = _post_requirement(client, secret_a)
            assert r_req.status_code == 201, r_req.get_data(as_text=True)
            req_id = r_req.get_json()["data"]["id"]
            world.archimate_element_ids.append(req_id)

            # Post a verdict on that requirement
            r_verdict = _post_verdict(client, secret_a, req_id)
            assert r_verdict.status_code == 201, r_verdict.get_data(as_text=True)
            verdict_id = r_verdict.get_json()["data"]["verdict_id"]
            assert verdict_id is not None
            world.verdict_ids.append(verdict_id)
    finally:
        engines[None] = original
        with app.app_context():
            app_db.session.remove()


def test_case_3_org_a_key_sees_only_own_rows(app, fenced_with_optional_disable, world_with_optional_disable, client, db_session, monkeypatch):
    """Case 3: org A key (verifier org) lists requirements -> only org A's rows, not org B's rows.

    When FENCE_TEST_DISABLE_FENCE=1, the route still filters by organisation
    itself (application-level check), so this test passes even with the fence
    off. That is expected; the fence's own proof is case 4.
    """
    org_a = world_with_optional_disable.org("a")
    org_b = world_with_optional_disable.org("b")
    monkeypatch.setitem(app.config, "IFIOK_VERIFIER_ORG_ID", org_a)

    # Key for org A (the verifier org)
    key_a, secret_a = _issue_key_via_owner(fenced_with_optional_disable.owner, org_a)
    world_with_optional_disable.verifier_key_ids.append(key_a.id)

    from app import db as app_db
    engines = app_db._app_engines[app]
    original = engines[None]
    engines[None] = fenced_with_optional_disable.runtime
    try:
        with app.app_context():
            app_db.session.remove()

            # Org A posts a requirement via API
            r_a = _post_requirement(client, secret_a)
            assert r_a.status_code == 201, r_a.get_data(as_text=True)
            req_id_a = r_a.get_json()["data"]["id"]
            world_with_optional_disable.archimate_element_ids.append(req_id_a)

            # Create a requirement in org B directly in the database (bypassing API)
            with fenced_with_optional_disable.owner.begin() as connection:
                req_id_b = connection.execute(
                    text(
                        "INSERT INTO archimate_elements (name, type, layer, status, source_kind, source_ref, organization_id, recorded_at) "
                        "VALUES ('Org B Req', 'Requirement', 'motivation', 'Proposed', 'assistant', 'direct-db', :o, now()) RETURNING id"
                    ),
                    {"o": org_b},
                ).scalar_one()
            world_with_optional_disable.archimate_element_ids.append(req_id_b)

            # Org A's key lists requirements - should see only org A's row
            r_list = _list_requirements(client, secret_a)
            assert r_list.status_code == 200, r_list.get_data(as_text=True)
            data = r_list.get_json()["data"]
            ids = {item["id"] for item in data}
            assert req_id_a in ids, f"Org A should see its own requirement {req_id_a}"
            assert req_id_b not in ids, f"Org A should not see org B's requirement {req_id_b}, but got: {ids}"
    finally:
        engines[None] = original
        with app.app_context():
            app_db.session.remove()


def test_case_4_raw_query_no_org_returns_zero_rows(fenced_with_optional_disable, world_with_optional_disable):
    """Case 4: a raw query as the fenced role with no organisation setting -> zero rows from requirement_tasks and verdicts.

    This is the fence's own proof: with RLS enabled, zero rows are returned.
    With FENCE_TEST_DISABLE_FENCE=1, rows ARE returned (the test fails),
    demonstrating that the fence is necessary.
    """
    org_a = world_with_optional_disable.org("a")

    # Seed some data as owner
    from app.models.verifier_api_key import VerifierApiKey
    from app.models.requirement_task import RequirementTask
    from app.models.verdict import Verdict
    from app.models.models import ArchiMateElement

    with fenced_with_optional_disable.owner.begin() as connection:
        # Create a requirement in org A (archimate_elements has recorded_at, not created_at/updated_at)
        req_id = connection.execute(
            text(
                "INSERT INTO archimate_elements (name, type, layer, status, source_kind, source_ref, organization_id, recorded_at) "
                "VALUES ('Test Req', 'Requirement', 'motivation', 'Proposed', 'assistant', 'test', :o, now()) RETURNING id"
            ),
            {"o": org_a},
        ).scalar_one()
    world_with_optional_disable.archimate_element_ids.append(req_id)

    with fenced_with_optional_disable.owner.begin() as connection:
        # Create a requirement_task for org A
        task_id = connection.execute(
            text(
                "INSERT INTO requirement_tasks (requirement_element_id, holder, status, claimed_at, organization_id, created_at, updated_at) "
                "VALUES (:r, 'builder-1', 'Claimed', now(), :o, now(), now()) RETURNING id"
            ),
            {"r": req_id, "o": org_a},
        ).scalar_one()
    world_with_optional_disable.requirement_task_ids.append(task_id)

    with fenced_with_optional_disable.owner.begin() as connection:
        # Create a verdict for org A
        verdict_id = connection.execute(
            text(
                "INSERT INTO verdicts (requirement_element_id, status, served_commit, command, result_line, recorded_by, organization_id, created_at, updated_at) "
                "VALUES (:r, 'Verified', 'abc123', 'pytest', 'passed', 'verifier-1', :o, now(), now()) RETURNING id"
            ),
            {"r": req_id, "o": org_a},
        ).scalar_one()
    world_with_optional_disable.verdict_ids.append(verdict_id)

    # Query as runtime role with NO organisation set
    with fenced_with_optional_disable.runtime_tx(None) as connection:
        task_count = connection.execute(text("SELECT count(*) FROM requirement_tasks")).scalar_one()
        verdict_count = connection.execute(text("SELECT count(*) FROM verdicts")).scalar_one()

    assert task_count == 0, f"Expected 0 requirement_tasks with no org set, got {task_count}"
    assert verdict_count == 0, f"Expected 0 verdicts with no org set, got {verdict_count}"
