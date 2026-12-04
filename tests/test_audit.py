"""Hash-chained audit log (ADR-0006). Ported from AccrualPlus ADR-0004's cases."""

import psycopg
import pytest

APPEND = "SELECT audit.append(%s, %s, 'school', 'x', NULL, %s::jsonb)"


def enter(conn, w):
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id])


def verify(conn, w):
    return conn.execute("SELECT ok, checked, first_bad_seq FROM audit.verify_chain(%s)", [w.tenant_id]).fetchone()


def test_append_builds_a_verifiable_chain(world, connect):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    seqs = [
        conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", f'{{"n": {i}}}']).fetchone()[0] for i in range(5)
    ]
    assert seqs == [1, 2, 3, 4, 5]
    assert verify(conn, w) == (True, 5, None)


def test_actor_comes_from_signed_context(world, connect):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", "{}"])
    row = conn.execute("SELECT actor_kind, actor_user_id FROM audit.audit_log").fetchone()
    assert row == ("user", w.user_id)


def test_chains_are_per_tenant(world, connect):
    a, b = world(), world()
    for w in (a, b):
        conn = connect("edu_app")
        enter(conn, w)
        conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", "{}"])
        conn.commit()
        enter(conn, w)
        assert [r[0] for r in conn.execute("SELECT seq FROM audit.audit_log")] == [1]


def test_cannot_append_to_another_tenants_chain(world, connect):
    a, b = world(), world()
    conn = connect("edu_app")
    enter(conn, a)
    with pytest.raises(psycopg.Error) as exc:
        conn.execute(APPEND, [b.tenant_id, "tenancy.school.updated", "{}"])
    assert exc.value.sqlstate == "LT003"


def test_cannot_append_without_context(connect, world):
    w = world()
    conn = connect("edu_app")
    with pytest.raises(psycopg.Error) as exc:
        conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", "{}"])
    assert exc.value.sqlstate == "LT001"


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO audit.audit_log (tenant_id, seq, occurred_at, actor_kind, action, prev_hash, hash) "
        "VALUES (%(t)s, 99, now(), 'user', 'a.b.c', '\\x00'::bytea, '\\x00'::bytea)",
        "UPDATE audit.audit_log SET after = '{\"forged\": true}' WHERE tenant_id = %(t)s",
        "DELETE FROM audit.audit_log WHERE tenant_id = %(t)s",
        "TRUNCATE audit.audit_log",
        "UPDATE audit.chain_heads SET last_seq = 0",
    ],
)
def test_runtime_cannot_write_the_log_directly(world, connect, sql):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", "{}"])
    with pytest.raises(psycopg.Error) as exc:
        conn.execute(sql, {"t": w.tenant_id})
    assert exc.value.sqlstate == "42501"


def test_even_the_owner_cannot_update_or_delete(world, connect, su):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    conn.execute(APPEND, [w.tenant_id, "tenancy.school.updated", "{}"])
    conn.commit()
    with pytest.raises(psycopg.Error) as exc:
        su.execute("UPDATE audit.audit_log SET after = '{}' WHERE tenant_id = %s", [w.tenant_id])
    assert exc.value.sqlstate == "LT020"
    with pytest.raises(psycopg.Error) as exc:
        su.execute("DELETE FROM audit.audit_log WHERE tenant_id = %s", [w.tenant_id])
    assert exc.value.sqlstate == "LT020"


def test_superuser_tampering_is_detected(world, connect, su):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    for i in range(3):
        conn.execute(APPEND, [w.tenant_id, "fees.invoice.updated", f'{{"amount": "{1000 + i}.00"}}'])
    conn.commit()
    # A superuser disables the guard, rewrites history, and puts the guard back.
    with su.transaction():
        su.execute("ALTER TABLE audit.audit_log DISABLE TRIGGER immutable_rows")
        su.execute(
            'UPDATE audit.audit_log SET after = \'{"amount": "1.00"}\' WHERE tenant_id = %s AND seq = 2', [w.tenant_id]
        )
        su.execute("ALTER TABLE audit.audit_log ENABLE TRIGGER immutable_rows")
    enter(conn, w)
    assert verify(conn, w) == (False, 1, 2)


def test_deleting_the_tail_is_detected(world, connect, su):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    for _ in range(3):
        conn.execute(APPEND, [w.tenant_id, "fees.invoice.updated", "{}"])
    conn.commit()
    with su.transaction():
        su.execute("ALTER TABLE audit.audit_log DISABLE TRIGGER immutable_rows")
        su.execute("DELETE FROM audit.audit_log WHERE tenant_id = %s AND seq = 3", [w.tenant_id])
        su.execute("ALTER TABLE audit.audit_log ENABLE TRIGGER immutable_rows")
    enter(conn, w)
    ok, checked, first_bad = verify(conn, w)
    assert (ok, checked, first_bad) == (False, 2, 3)


def test_action_names_are_validated(world, connect):
    w = world()
    conn = connect("edu_app")
    enter(conn, w)
    with pytest.raises(psycopg.Error) as exc:
        conn.execute(APPEND, [w.tenant_id, "not a valid action", "{}"])
    assert exc.value.sqlstate == "23514"
