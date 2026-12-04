"""Cross-tenant leakage probes (THREAT_MODEL §2; ported approach from AccrualPlus test/leakage).

For EVERY table that has a tenant_id column, as EVERY runtime role, with a
valid context for tenant B, try to read, update, delete and insert tenant A's
rows. Each probe must find nothing or be refused. A positive control proves
the probe isn't vacuous: tenant A can see its own row.

Completeness is enforced: a new tenant table without a SAMPLES entry fails the
build, and so does any table in our schemas without RLS forced.
"""

from __future__ import annotations

import os

import psycopg
import pytest

from tests.factories import make_session

SCHEMAS = ("core", "audit")
ROLES = ("edu_app", "edu_worker")

# Tables that hold no tenant_id. Each is protected another way (documented here).
GLOBAL_TABLES = {
    "core.tenants": "RLS: a request sees only its own tenant row",
    "core.users": "RLS: self + members of the current tenant; secrets column-revoked",
    "core.sessions": "RLS: own sessions only; token_hash column-revoked",
}


def sample_row(table: str, tenant_id, w) -> dict | None:
    """A row that would be valid for tenant A in every way except the tenant boundary."""
    return {
        "core.memberships": {"tenant_id": tenant_id, "user_id": w.user_id, "kind": "parent", "status": "active"},
        "core.api_keys": {"tenant_id": tenant_id, "name": "probe", "key_hash": os.urandom(32)},
        "core.schools": {"tenant_id": tenant_id, "name": "Probe", "school_type": "day"},
        "core.campuses": {"tenant_id": tenant_id, "school_id": w.school["id"], "name": "Probe"},
        "core.numbering_series": {"tenant_id": tenant_id, "key": "probe.series"},
        "core.outbox": {"tenant_id": tenant_id, "topic": "probe.event", "payload": '{"x": 1}'},
        "audit.audit_log": {
            "tenant_id": tenant_id,
            "seq": 999,
            "occurred_at": "2026-01-01T00:00:00Z",
            "actor_kind": "user",
            "action": "probe.forged.event",
            "prev_hash": b"\x00" * 32,
            "hash": b"\x00" * 32,
        },
        "audit.chain_heads": {"tenant_id": tenant_id},
        "audit.chain_checkpoints": {"tenant_id": tenant_id, "seq": 1, "hash": b"\x00" * 32, "anchor_ref": "probe"},
    }.get(table)


def tenant_tables(su) -> list[str]:
    rows = su.execute(
        """SELECT table_schema || '.' || table_name FROM information_schema.columns
            WHERE column_name = 'tenant_id' AND table_schema = ANY(%s)
            ORDER BY 1""",
        [list(SCHEMAS)],
    ).fetchall()
    return [r[0] for r in rows]


# Collected at import time from the same list the completeness test checks.
TENANT_TABLES = [
    "audit.audit_log",
    "audit.chain_checkpoints",
    "audit.chain_heads",
    "core.api_keys",
    "core.campuses",
    "core.memberships",
    "core.numbering_series",
    "core.outbox",
    "core.schools",
]
RUNTIME_CAN_READ = {
    "audit.audit_log",
    "core.campuses",
    "core.memberships",
    "core.numbering_series",
    "core.outbox",
    "core.schools",
    "core.api_keys",
    "audit.chain_checkpoints",
}


def _insert_sql(table, row):
    cols = ", ".join(row)
    return f"INSERT INTO {table} ({cols}) VALUES ({', '.join(['%s'] * len(row))})", list(row.values())


@pytest.fixture
def pair(world, su):
    """Tenant A with one seeded row in every tenant table, and tenant B as the attacker."""
    a, b = world(), world()
    # Seed every tenant table for A (superuser; setup only). Some already exist from World.
    for table in TENANT_TABLES:
        exists = su.execute(f"SELECT count(*) FROM {table} WHERE tenant_id = %s", [a.tenant_id]).fetchone()[0]
        if not exists:
            row = sample_row(table, a.tenant_id, a)
            if table == "core.memberships":
                row["kind"] = "alumni"
            su.execute(*_insert_sql(table, row))
    return a, b


def attacker(connect, role, b):
    conn = connect(role)
    if role == "edu_worker":
        conn.execute("SELECT ctx.enter_system(%s, 'leakage probe')", [b.tenant_id])
    else:
        conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [make_session(b.user_id), b.tenant_id])
    return conn


def outcome(conn, sql, params=()):
    """Return ('rows', n) / ('count', n) on success or ('error', sqlstate)."""
    try:
        cur = conn.execute(sql, params)
        result = ("count", cur.fetchone()[0]) if cur.description else ("rows", cur.rowcount)
    except psycopg.Error as exc:
        result = ("error", exc.sqlstate)
    conn.rollback()
    return result


def test_every_tenant_table_is_covered(su):
    assert tenant_tables(su) == sorted(TENANT_TABLES), "new tenant table: add it to TENANT_TABLES and sample_row()"


def test_every_table_in_our_schemas_forces_rls(su):
    rows = su.execute(
        """SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind = 'r' AND n.nspname = ANY(%s)
              AND NOT (c.relrowsecurity AND c.relforcerowsecurity)""",
        [list(SCHEMAS)],
    ).fetchall()
    assert rows == []


def test_global_tables_are_documented(su):
    rows = su.execute(
        """SELECT t.table_schema || '.' || t.table_name FROM information_schema.tables t
            WHERE t.table_schema = ANY(%s) AND t.table_type = 'BASE TABLE'
              AND NOT EXISTS (SELECT 1 FROM information_schema.columns c
                               WHERE c.table_schema = t.table_schema AND c.table_name = t.table_name
                                 AND c.column_name = 'tenant_id')""",
        [list(SCHEMAS)],
    ).fetchall()
    assert {r[0] for r in rows} == set(GLOBAL_TABLES)


@pytest.mark.leakage
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_cannot_read_other_tenant(pair, connect, role, table):
    a, b = pair
    conn = attacker(connect, role, b)
    result = outcome(conn, f"SELECT count(*) FROM {table} WHERE tenant_id = %s", [a.tenant_id])
    assert result in {("count", 0), ("error", "42501")}


@pytest.mark.leakage
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_cannot_update_other_tenant(pair, connect, role, table):
    a, b = pair
    conn = attacker(connect, role, b)
    result = outcome(conn, f"UPDATE {table} SET tenant_id = tenant_id WHERE tenant_id = %s", [a.tenant_id])
    assert result in {("rows", 0), ("error", "42501"), ("error", "LT020")}


@pytest.mark.leakage
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_cannot_delete_other_tenant(pair, connect, role, table):
    a, b = pair
    conn = attacker(connect, role, b)
    result = outcome(conn, f"DELETE FROM {table} WHERE tenant_id = %s", [a.tenant_id])
    assert result in {("rows", 0), ("error", "42501"), ("error", "LT020")}


@pytest.mark.leakage
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_cannot_insert_into_other_tenant(pair, connect, role, table):
    a, b = pair
    conn = attacker(connect, role, b)
    row = sample_row(table, a.tenant_id, a)
    result = outcome(conn, *_insert_sql(table, row))
    assert result == ("error", "42501"), result


@pytest.mark.leakage
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_cannot_move_own_row_into_other_tenant(pair, connect, role, table):
    a, b = pair
    conn = attacker(connect, role, b)
    result = outcome(conn, f"UPDATE {table} SET tenant_id = %s WHERE tenant_id = %s", [a.tenant_id, b.tenant_id])
    # Either nothing to move, refused by WITH CHECK / grants, or blocked by the audit guard.
    assert result in {("rows", 0), ("error", "42501"), ("error", "LT020"), ("error", "23503")} or result == (
        "error",
        "23505",
    )


@pytest.mark.leakage
@pytest.mark.parametrize("table", sorted(RUNTIME_CAN_READ))
def test_positive_control_owner_sees_own_rows(pair, connect, table):
    a, _ = pair
    conn = attacker(connect, "edu_app", a)
    assert outcome(conn, f"SELECT count(*) FROM {table} WHERE tenant_id = %s", [a.tenant_id])[1] >= 1


@pytest.mark.leakage
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_no_context_reads_nothing(pair, connect, table):
    conn = connect("edu_app")
    result = outcome(conn, f"SELECT count(*) FROM {table}")
    assert result in {("error", "LT001"), ("error", "42501")}


@pytest.mark.leakage
def test_global_tables_do_not_leak(pair, connect):
    a, b = pair
    for sql, param in [
        ("SELECT count(*) FROM core.tenants WHERE id = %s", a.tenant_id),
        ("SELECT count(*) FROM core.users WHERE id = %s", a.user_id),
        ("SELECT count(*) FROM core.sessions WHERE user_id = %s", a.user_id),
    ]:
        conn = attacker(connect, "edu_app", b)  # outcome() rolls back, so enter afresh per probe
        assert outcome(conn, sql, [param]) == ("count", 0), sql
