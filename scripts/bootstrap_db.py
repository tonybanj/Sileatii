#!/usr/bin/env python
"""Create cluster roles, the database and extensions, then run migrations as edu_migrator.

Dev / CI only. In production the infrastructure admin runs db/roles/00_roles.sql once,
passwords come from the secrets manager, and the deploy pipeline runs
`manage.py migrate --database migrator`.

Usage:
    python scripts/bootstrap_db.py            # create if missing, then migrate
    python scripts/bootstrap_db.py --reset    # drop and recreate the database first
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]

LOGIN_ROLE_PASSWORDS = {
    "edu_app": "EDU_APP_PASSWORD",
    "edu_worker": "EDU_WORKER_PASSWORD",
    "edu_auth": "EDU_AUTH_PASSWORD",
    "edu_provisioner": "EDU_PROVISIONER_PASSWORD",
    "edu_migrator": "EDU_MIGRATOR_PASSWORD",
    "edu_platform": "EDU_PLATFORM_PASSWORD",
    "edu_reporting_ro": "EDU_REPORTING_RO_PASSWORD",
}


def superuser_dsn(dbname: str = "postgres") -> str:
    base = os.environ.get("DB_SUPERUSER_DSN", "postgresql://postgres:postgres@127.0.0.1:5432/postgres")
    return psycopg.conninfo.make_conninfo(base, dbname=dbname)


def create_roles(conn: psycopg.Connection) -> None:
    conn.execute((ROOT / "db" / "roles" / "00_roles.sql").read_text())
    for role, env_name in LOGIN_ROLE_PASSWORDS.items():
        password = os.environ.get(env_name)
        if password:
            conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))


def create_database(conn: psycopg.Connection, name: str, reset: bool) -> bool:
    exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone()
    if exists and reset:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        exists = None
    if exists:
        return False
    ident = sql.Identifier(name)
    conn.execute(sql.SQL("CREATE DATABASE {} OWNER edu_owner").format(ident))
    conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(ident))
    conn.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO edu_runtime, edu_migrator, edu_platform, edu_reporting_ro").format(
            ident
        )
    )
    conn.execute(sql.SQL("GRANT CREATE ON DATABASE {} TO edu_security").format(ident))
    conn.execute(sql.SQL('ALTER DATABASE {} SET search_path = "$user", public, ext').format(ident))
    return True


def prepare_database(name: str) -> None:
    with psycopg.connect(superuser_dsn(name), autocommit=True) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ext AUTHORIZATION edu_owner")
        for extension in ("pgcrypto", "citext", "btree_gist"):
            conn.execute(sql.SQL("CREATE EXTENSION IF NOT EXISTS {} SCHEMA ext").format(sql.Identifier(extension)))
        conn.execute("GRANT USAGE ON SCHEMA ext TO PUBLIC")
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")


def bootstrap(reset: bool = False, migrate: bool = True) -> None:
    name = os.environ.get("DB_NAME", "sileatii")
    with psycopg.connect(superuser_dsn(), autocommit=True) as conn:
        create_roles(conn)
        created = create_database(conn, name, reset)
    if created:
        prepare_database(name)
    if migrate:
        from django.core.management import call_command
        from django.db import connections

        connections.close_all()
        call_command("migrate", database="migrator", interactive=False, verbosity=0)
        connections.close_all()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="drop and recreate the database")
    parser.add_argument("--no-migrate", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    import django

    django.setup()
    bootstrap(reset=args.reset, migrate=not args.no_migrate)
    print(f"Database {os.environ.get('DB_NAME', 'sileatii')} ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
