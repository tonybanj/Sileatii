"""Signed tenant context (ADR-0003). Ported from AccrualPlus ADR-0008's verified cases."""

import psycopg
import pytest

from tests.factories import MembershipFactory, TenantFactory, UserFactory, make_api_key, make_session


def sqlstate(conn, sql, params=()):
    try:
        conn.execute(sql, params)
    except psycopg.Error as exc:
        conn.rollback()
        return exc.sqlstate
    conn.rollback()
    return None


def test_no_context_fails_closed(world, connect):
    world()
    conn = connect("edu_app")
    assert sqlstate(conn, "SELECT count(*) FROM core.schools") == "LT001"


def test_raw_set_config_is_rejected(world, connect):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", [str(w.tenant_id)])
    with pytest.raises(psycopg.Error) as exc:
        conn.execute("SELECT count(*) FROM core.schools")
    assert exc.value.sqlstate == "LT002"


def test_forged_signature_is_rejected(world, connect):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", [str(w.tenant_id)])
    conn.execute("SELECT set_config('app.actor_kind', 'user', true)")
    conn.execute("SELECT set_config('app.ctx_sig', repeat('a', 64), true)")
    with pytest.raises(psycopg.Error) as exc:
        conn.execute("SELECT count(*) FROM core.schools")
    assert exc.value.sqlstate == "LT002"


def test_tampering_mid_transaction_is_rejected(world, connect):
    a, b = world(), world()
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [a.token, a.tenant_id])
    assert conn.execute("SELECT count(*) FROM core.schools").fetchone()[0] == 1
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", [str(b.tenant_id)])
    with pytest.raises(psycopg.Error) as exc:
        conn.execute("SELECT count(*) FROM core.schools")
    assert exc.value.sqlstate == "LT002"


def test_replayed_signature_in_new_transaction_is_rejected(world, connect):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id])
    sig = conn.execute("SELECT current_setting('app.ctx_sig')").fetchone()[0]
    conn.commit()
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", [str(w.tenant_id)])
    conn.execute("SELECT set_config('app.user_id', %s, true)", [str(w.user_id)])
    conn.execute("SELECT set_config('app.actor_kind', 'user', true)")
    conn.execute("SELECT set_config('app.ctx_sig', %s, true)", [sig])
    with pytest.raises(psycopg.Error) as exc:
        conn.execute("SELECT count(*) FROM core.schools")
    assert exc.value.sqlstate == "LT002"


def test_context_dies_at_commit(world, connect):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id])
    conn.commit()
    assert sqlstate(conn, "SELECT count(*) FROM core.schools") == "LT001"


def test_valid_session_sees_own_tenant(world, connect):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id])
    assert conn.execute("SELECT id FROM core.schools").fetchall() == [(w.school["id"],)]


@pytest.mark.parametrize(
    "case, expected",
    [
        ("bad_token", "LT004"),
        ("expired", "LT004"),
        ("revoked", "LT004"),
        ("pending_mfa", "LT005"),
        ("not_member", "LT003"),
        ("unknown_tenant", "LT003"),
        ("suspended_member", "LT003"),
        ("suspended_tenant", "LT006"),
        ("locked_user", "LT004"),
    ],
)
def test_enter_tenant_refusals(world, connect, su, case, expected):
    w = world()
    tenant_id, token = w.tenant_id, w.token
    if case == "bad_token":
        token = "not-a-real-token"
    elif case == "expired":
        token = make_session(w.user_id, expired=True)
    elif case == "revoked":
        token = make_session(w.user_id, revoked=True)
    elif case == "pending_mfa":
        token = make_session(w.user_id, stage="pending_mfa")
    elif case == "not_member":
        tenant_id = world().tenant_id
    elif case == "unknown_tenant":
        tenant_id = "00000000-0000-7000-8000-00000000dead"
    elif case == "suspended_member":
        su.execute("UPDATE core.memberships SET status = 'suspended' WHERE user_id = %s", [w.user_id])
    elif case == "suspended_tenant":
        su.execute("UPDATE core.tenants SET status = 'suspended' WHERE id = %s", [w.tenant_id])
    elif case == "locked_user":
        su.execute("UPDATE core.users SET status = 'locked' WHERE id = %s", [w.user_id])
    conn = connect("edu_app")
    assert sqlstate(conn, "SELECT * FROM ctx.enter_tenant(%s, %s)", [token, tenant_id]) == expected


def test_revoking_membership_takes_effect_on_next_transaction(world, connect, su):
    w = world()
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id])
    conn.commit()
    su.execute("UPDATE core.memberships SET status = 'ended' WHERE user_id = %s", [w.user_id])
    assert sqlstate(conn, "SELECT * FROM ctx.enter_tenant(%s, %s)", [w.token, w.tenant_id]) == "LT003"


def test_user_with_two_schools_switches_cleanly(su, connect):
    a, b = TenantFactory(), TenantFactory()
    user = UserFactory()
    MembershipFactory(tenant_id=a["id"], user_id=user["id"], kind="parent")
    MembershipFactory(tenant_id=b["id"], user_id=user["id"], kind="parent")
    su.execute(
        "INSERT INTO core.schools (tenant_id, name, school_type) VALUES (%s, 'A', 'day'), (%s, 'B', 'day')",
        [a["id"], b["id"]],
    )
    token = make_session(user["id"])
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [token, a["id"]])
    assert [r[0] for r in conn.execute("SELECT name FROM core.schools")] == ["A"]
    conn.commit()
    conn.execute("SELECT * FROM ctx.enter_tenant(%s, %s)", [token, b["id"]])
    assert [r[0] for r in conn.execute("SELECT name FROM core.schools")] == ["B"]


def test_api_key_context(world, connect):
    w = world()
    key = make_api_key(w.tenant_id)
    conn = connect("edu_app")
    conn.execute("SELECT * FROM ctx.enter_api_key(%s)", [key])
    assert conn.execute("SELECT count(*) FROM core.schools").fetchone()[0] == 1
    conn.rollback()
    assert sqlstate(conn, "SELECT * FROM ctx.enter_api_key(%s)", [make_api_key(w.tenant_id, revoked=True)]) == "LT004"


@pytest.mark.parametrize(
    "role, allowed", [("edu_worker", True), ("edu_provisioner", True), ("edu_app", False), ("edu_auth", False)]
)
def test_system_context_only_for_worker_and_provisioner(world, connect, role, allowed):
    w = world()
    conn = connect(role)
    result = sqlstate(conn, "SELECT ctx.enter_system(%s, 'nightly job')", [w.tenant_id])
    assert (result is None) is allowed
    if not allowed:
        assert result == "LT007"


def test_system_context_needs_a_reason(world, connect):
    w = world()
    conn = connect("edu_worker")
    assert sqlstate(conn, "SELECT ctx.enter_system(%s, '')", [w.tenant_id]) == "LT007"


def test_unknown_slug_resolves_to_nothing(connect, world):
    w = world()
    conn = connect("edu_app")
    assert conn.execute("SELECT ctx.resolve_tenant(%s)", [w.tenant["slug"]]).fetchone()[0] == w.tenant_id
    assert conn.execute("SELECT ctx.resolve_tenant('no-such-school')").fetchone()[0] is None
    assert conn.execute("SELECT ctx.resolve_tenant('platform')").fetchone()[0] is None
