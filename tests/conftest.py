"""Test setup against a real PostgreSQL 16 (no mocks for anything security-related).

The whole database is rebuilt once per run by scripts/bootstrap_db.py, exactly as
in CI and production: same roles, same SQL, same migrations. Tests never flush
tables (the runtime roles can't); each test creates its own tenants instead.
"""

from __future__ import annotations

import os

import psycopg
import pytest
from django.conf import settings

from tests import factories

ROLE_PASSWORD_ENV = {
    "edu_app": "EDU_APP_PASSWORD",
    "edu_worker": "EDU_WORKER_PASSWORD",
    "edu_auth": "EDU_AUTH_PASSWORD",
    "edu_provisioner": "EDU_PROVISIONER_PASSWORD",
    "edu_migrator": "EDU_MIGRATOR_PASSWORD",
}


@pytest.fixture(scope="session")
def django_db_setup(django_db_blocker):
    """Replace pytest-django's test-database creation with our own bootstrap."""
    from scripts.bootstrap_db import bootstrap

    with django_db_blocker.unblock():
        # KEEP_TEST_DB=1 reuses the database as-is (used for mutation testing).
        bootstrap(reset=os.environ.get("KEEP_TEST_DB") != "1")


@pytest.fixture(autouse=True)
def _db_access(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        yield


@pytest.fixture(scope="session")
def su(django_db_setup):
    """Superuser connection to the test database (fixture setup and tamper tests only)."""
    from scripts.bootstrap_db import superuser_dsn

    conn = psycopg.connect(superuser_dsn(settings.DATABASES["default"]["NAME"]), autocommit=True)
    factories.set_connection(conn)
    yield conn
    conn.close()


@pytest.fixture
def world(su):
    return factories.World


@pytest.fixture
def connect():
    """Open a raw connection as one of the runtime roles. Closed after the test."""
    opened = []
    db = settings.DATABASES["default"]

    def _connect(role: str = "edu_app") -> psycopg.Connection:
        conn = psycopg.connect(
            host=db["HOST"],
            port=db["PORT"],
            dbname=db["NAME"],
            user=role,
            password=os.environ[ROLE_PASSWORD_ENV[role]],
        )
        opened.append(conn)
        return conn

    yield _connect
    for conn in opened:
        conn.close()
