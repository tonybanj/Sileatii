"""Database role model (ADR-0004): who can do what, independent of application code."""

import psycopg
import pytest

RUNTIME = ["edu_app", "edu_worker", "edu_auth", "edu_provisioner"]
WRITERS = ["edu_owner", "edu_security", "edu_audit_writer", "edu_ledger_writer"]


def refused(conn, sql, params=()):
    try:
        conn.execute(sql, params)
    except psycopg.Error as exc:
        conn.rollback()
        return exc.sqlstate
    conn.rollback()
    return None


def test_no_role_is_superuser_or_bypasses_rls(su):
    rows = su.execute(
        "SELECT rolname FROM pg_roles WHERE rolname LIKE 'edu\\_%' AND (rolsuper OR rolbypassrls)"
    ).fetchall()
    assert rows == []


def test_writer_roles_cannot_log_in(su):
    rows = su.execute("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s) AND rolcanlogin", [WRITERS]).fetchall()
    assert rows == []


@pytest.mark.parametrize("role", RUNTIME)
def test_runtime_roles_own_nothing(su, role):
    owned = su.execute(
        """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE pg_get_userbyid(c.relowner) = %s AND n.nspname IN ('core','audit','ctx','ctx_private','ledger')""",
        [role],
    ).fetchall()
    assert owned == []


@pytest.mark.parametrize("role", RUNTIME)
@pytest.mark.parametrize("target", WRITERS)
def test_runtime_roles_cannot_become_writers(connect, role, target):
    conn = connect(role)
    assert refused(conn, f"SET ROLE {target}") == "42501"


@pytest.mark.parametrize("role", RUNTIME)
def test_context_secret_is_unreachable(connect, role):
    conn = connect(role)
    assert refused(conn, "SELECT secret FROM ctx_private.context_secret") == "42501"


@pytest.mark.parametrize(
    "fn",
    [
        "ctx._sign('x')",
        "ctx._payload()",
        "ctx._valid()",
        "ctx._set_context(NULL, NULL, NULL, NULL, 'system')",
        "ctx._session_by_token('x')",
    ],
)
def test_private_context_helpers_are_not_executable(connect, fn):
    conn = connect("edu_app")
    assert refused(conn, f"SELECT {fn}") == "42501"


@pytest.mark.parametrize("column", ["password_hash"])
def test_runtime_cannot_read_password_hashes(connect, column):
    conn = connect("edu_app")
    assert refused(conn, f"SELECT {column} FROM core.users") == "42501"


def test_runtime_cannot_read_session_token_hashes(connect):
    conn = connect("edu_app")
    assert refused(conn, "SELECT token_hash FROM core.sessions") == "42501"
    assert refused(conn, "SELECT key_hash FROM core.api_keys") == "42501"


def test_runtime_cannot_create_objects(connect):
    conn = connect("edu_app")
    assert refused(conn, "CREATE TABLE core.evil (id int)") == "42501"
    assert refused(conn, "CREATE TABLE public.evil (id int)") == "42501"
    assert refused(conn, "CREATE FUNCTION public.evil() RETURNS int LANGUAGE sql AS 'SELECT 1'") == "42501"


def test_every_security_definer_function_pins_search_path(su):
    rows = su.execute(
        """SELECT n.nspname || '.' || p.proname
             FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE p.prosecdef AND n.nspname IN ('ctx','audit','core','ledger')
              AND NOT EXISTS (SELECT 1 FROM unnest(coalesce(p.proconfig, '{}')) c WHERE c LIKE 'search_path=%%')"""
    ).fetchall()
    assert rows == []


def test_no_function_is_executable_by_public(su):
    rows = su.execute(
        """SELECT n.nspname || '.' || p.proname
             FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname IN ('ctx','audit','core','ledger')
              AND has_function_privilege('public', p.oid, 'EXECUTE')"""
    ).fetchall()
    assert rows == []
