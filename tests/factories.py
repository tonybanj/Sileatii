"""Test data factories (factory_boy).

Fixtures are written with a superuser connection, which bypasses RLS. This is
setup only: every assertion about isolation is made through the real runtime
roles. Production creates tenants through the provisioner (Phase 1 Step 4).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import factory

_conn = None  # set by conftest to a superuser psycopg connection (autocommit)


def set_connection(conn) -> None:
    global _conn
    _conn = conn


def _insert(table: str, row: dict) -> dict:
    cols = ", ".join(row)
    marks = ", ".join(["%s"] * len(row))
    returned = _conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks}) RETURNING id", list(row.values()))
    row["id"] = returned.fetchone()[0]
    return row


def sha256(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def table(name: str) -> type:
    """A stand-in 'model' that only knows which table to insert into."""
    return type(f"Row[{name}]", (), {"table": name})


class RowFactory(factory.Factory):
    class Meta:
        model = dict
        abstract = True

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return _insert(model_class.table, dict(kwargs))


class TenantFactory(RowFactory):
    class Meta:
        model = table("core.tenants")

    slug = factory.Sequence(lambda n: f"school{n}-{uuid.uuid4().hex[:6]}")
    name = factory.Faker("company")
    kind = "school_group"
    status = "active"


class UserFactory(RowFactory):
    class Meta:
        model = table("core.users")

    email = factory.Sequence(lambda n: f"user{n}-{uuid.uuid4().hex[:6]}@example.test")
    full_name = factory.Faker("name")
    status = "active"


class MembershipFactory(RowFactory):
    class Meta:
        model = table("core.memberships")

    tenant_id = None
    user_id = None
    kind = "staff"
    status = "active"


class SchoolFactory(RowFactory):
    class Meta:
        model = table("core.schools")

    tenant_id = None
    name = factory.Faker("company")
    school_type = "mixed"


class CampusFactory(RowFactory):
    class Meta:
        model = table("core.campuses")

    tenant_id = None
    school_id = None
    name = factory.Sequence(lambda n: f"Campus {n}")


def make_session(user_id, *, stage="active", expired=False, revoked=False) -> str:
    """Create a session and return the raw token (only its hash is stored)."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    _insert(
        "core.sessions",
        {
            "user_id": user_id,
            "token_hash": sha256(token),
            "stage": stage,
            "expires_at": now - timedelta(minutes=1) if expired else now + timedelta(hours=8),
            "revoked_at": now if revoked else None,
        },
    )
    return token


def make_api_key(tenant_id, *, revoked=False) -> str:
    key = "sk_test_" + secrets.token_urlsafe(24)
    _insert(
        "core.api_keys",
        {
            "tenant_id": tenant_id,
            "name": "test key",
            "key_hash": sha256(key),
            "revoked_at": datetime.now(UTC) if revoked else None,
        },
    )
    return key


class World:
    """A tenant with one active staff user, a session, a school and a campus."""

    def __init__(self, status: str = "active"):
        self.tenant = TenantFactory(status=status)
        self.tenant_id = self.tenant["id"]
        self.user = UserFactory()
        self.user_id = self.user["id"]
        MembershipFactory(tenant_id=self.tenant_id, user_id=self.user_id)
        self.token = make_session(self.user_id)
        self.school = SchoolFactory(tenant_id=self.tenant_id)
        self.campus = CampusFactory(tenant_id=self.tenant_id, school_id=self.school["id"])
