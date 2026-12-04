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

SCHEMAS = ("core", "audit", "ledger")
ROLES = ("edu_app", "edu_worker")

# Tables that hold no tenant_id. Each is protected another way (documented here).
GLOBAL_TABLES = {
    "core.tenants": "RLS: a request sees only its own tenant row",
    "core.users": "RLS: self + members of the current tenant; secrets column-revoked",
    "core.sessions": "RLS: own sessions only; token_hash column-revoked",
    "ledger.currencies": "ISO 4217 reference data; read-only for every runtime role",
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
        # Ledger rows reference tenant A's real objects, so only the tenant boundary can refuse them.
        "ledger.entities": {"tenant_id": tenant_id, "code": "PROBE", "legal_name": "Probe Ltd", "base_currency": "NGN"},
        "ledger.accounts": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "code": "9999",
            "name": "Probe",
            "type": "asset",
            "subtype": "bank",
        },
        "ledger.fiscal_years": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "name": "FY2099",
            "start_date": "2099-01-01",
            "end_date": "2099-12-31",
        },
        "ledger.periods": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "fiscal_year_id": w.ledger["fy"],
            "period_no": 50,
            "name": "probe",
            "start_date": "2098-01-01",
            "end_date": "2098-01-31",
        },
        "ledger.dimensions": {"tenant_id": tenant_id, "key": "probe", "name": "Probe"},
        "ledger.dimension_values": {
            "tenant_id": tenant_id,
            "dimension_id": w.ledger["dim"],
            "code": "PRB",
            "name": "Probe",
        },
        "ledger.journal_entries": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "entry_date": "2026-01-05",
            "description": "Planted",
            "base_currency": "NGN",
        },
        "ledger.journal_lines": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "entry_id": w.ledger["entry"],
            "line_no": 99,
            "account_id": w.ledger["account"],
            "currency_code": "NGN",
            "debit": 1,
        },
        "ledger.period_balances": {
            "tenant_id": tenant_id,
            "entity_id": w.ledger["entity"],
            "account_id": w.ledger["account"],
            "period_id": w.ledger["period"],
            "currency_code": "NGN",
            "base_debit": 5,
        },
        "ledger.fx_rates": {
            "tenant_id": tenant_id,
            "from_currency": "USD",
            "to_currency": "NGN",
            "rate_date": "2098-01-01",
            "rate": 1,
            "source": "probe",
        },
    }.get(table)


def tenant_tables(su) -> list[str]:
    rows = su.execute(
        """SELECT c.table_schema || '.' || c.table_name FROM information_schema.columns c
             JOIN information_schema.tables t USING (table_schema, table_name)
            WHERE c.column_name = 'tenant_id' AND c.table_schema = ANY(%s) AND t.table_type = 'BASE TABLE'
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
    "ledger.accounts",
    "ledger.dimension_values",
    "ledger.dimensions",
    "ledger.entities",
    "ledger.fiscal_years",
    "ledger.fx_rates",
    "ledger.journal_entries",
    "ledger.journal_lines",
    "ledger.period_balances",
    "ledger.periods",
]
# Refusals other than 42501 that still mean "blocked": a guard trigger that cannot see the
# other tenant's parent row fires before the policy check.
INSERT_REFUSALS = {"ledger.journal_lines": {"42501", "LG002"}}
RUNTIME_CAN_READ = {
    *(t for t in TENANT_TABLES if t.startswith("ledger.")),
    "audit.audit_log",
    "core.campuses",
    "core.memberships",
    "core.numbering_series",
    "core.outbox",
    "core.schools",
    "core.api_keys",
    "audit.chain_checkpoints",
}


def seed_ledger(su, w) -> None:
    """A minimal set of books for a World (superuser; setup only)."""
    t = w.tenant_id

    def q(sql, *params):
        return su.execute(sql, params).fetchone()[0]

    entity = q(
        "INSERT INTO ledger.entities (tenant_id, code, legal_name, base_currency) "
        "VALUES (%s, 'MAIN', 'Seed Ltd', 'NGN') RETURNING id",
        t,
    )
    account = q(
        "INSERT INTO ledger.accounts (tenant_id, entity_id, code, name, type, subtype) "
        "VALUES (%s, %s, '1000', 'Bank', 'asset', 'bank') RETURNING id",
        t,
        entity,
    )
    fy = q(
        "INSERT INTO ledger.fiscal_years (tenant_id, entity_id, name, start_date, end_date) "
        "VALUES (%s, %s, 'FY2026', '2026-01-01', '2026-12-31') RETURNING id",
        t,
        entity,
    )
    period = q(
        "INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, start_date, "
        "end_date) VALUES (%s, %s, %s, 1, '2026-01', '2026-01-01', '2026-01-31') RETURNING id",
        t,
        entity,
        fy,
    )
    dim = q("INSERT INTO ledger.dimensions (tenant_id, key, name) VALUES (%s, 'department', 'Dept') RETURNING id", t)
    q(
        "INSERT INTO ledger.dimension_values (tenant_id, dimension_id, code, name) "
        "VALUES (%s, %s, 'OPS', 'Ops') RETURNING id",
        t,
        dim,
    )
    entry = q(
        "INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, description, base_currency) "
        "VALUES (%s, %s, '2026-01-05', 'Seed draft', 'NGN') RETURNING id",
        t,
        entity,
    )
    su.execute(
        "INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, "
        "currency_code, debit) VALUES (%s, %s, %s, 1, %s, 'NGN', 10)",
        [t, entity, entry, account],
    )
    su.execute(
        "INSERT INTO ledger.period_balances (tenant_id, entity_id, account_id, period_id, currency_code, "
        "base_debit) VALUES (%s, %s, %s, %s, 'NGN', 10)",
        [t, entity, account, period],
    )
    su.execute(
        "INSERT INTO ledger.fx_rates (tenant_id, from_currency, to_currency, rate_date, rate, source) "
        "VALUES (%s, 'USD', 'NGN', '2026-01-02', 1500, 'seed')",
        [t],
    )
    w.ledger = {"entity": entity, "account": account, "fy": fy, "period": period, "dim": dim, "entry": entry}


def _insert_sql(table, row):
    cols = ", ".join(row)
    return f"INSERT INTO {table} ({cols}) VALUES ({', '.join(['%s'] * len(row))})", list(row.values())


@pytest.fixture
def pair(world, su):
    """Tenant A with one seeded row in every tenant table, and tenant B as the attacker."""
    a, b = world(), world()
    seed_ledger(su, a)
    seed_ledger(su, b)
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
    assert result[0] == "error" and result[1] in INSERT_REFUSALS.get(table, {"42501"}), result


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
    if table == "ledger.fx_rates":
        # Shared market rates (tenant_id NULL) are public by design; no school's own rate may show.
        result = outcome(conn, f"SELECT count(*) FROM {table} WHERE tenant_id IS NOT NULL")
        assert result in {("count", 0), ("error", "LT001"), ("error", "42501")}
        return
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
