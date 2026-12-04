"""Entering the signed database context (ADR-0003).

Every unit of work that touches tenant data runs inside one of these context
managers. Each opens a transaction on the right role's connection, asks the
database to validate the credential and sign the context, then mirrors the
result into Python contextvars. When the block exits the transaction ends and
the database context dies with it.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager

from django.db import DatabaseError, connections, transaction

from . import context
from .errors import ContextError, translate


def _call(using: str, sql: str, params: list):
    try:
        with connections[using].cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()
    except DatabaseError as exc:
        err = translate(exc)
        if err is not None:
            raise err from exc
        raise


@contextmanager
def tenant_session(session_token: str, tenant_id: uuid.UUID, using: str = "default"):
    """Interactive request: the user's session must have an active membership in the tenant."""
    with transaction.atomic(using=using):
        row = _call(using, "SELECT user_id FROM ctx.enter_tenant(%s, %s)", [session_token, tenant_id])
        with context._bind(tenant_id, row[0], "user", using):
            yield row[0]


@contextmanager
def api_key_session(api_key: str, using: str = "default"):
    with transaction.atomic(using=using):
        tenant_id, _key_id = _call(using, "SELECT tenant_id, api_key_id FROM ctx.enter_api_key(%s)", [api_key])
        with context._bind(tenant_id, None, "api_key", using):
            yield tenant_id


@contextmanager
def system_session(tenant_id: uuid.UUID, reason: str, using: str = "worker"):
    """Background jobs and provisioning. The database refuses this for any role but worker/provisioner."""
    if not reason or len(reason.strip()) < 3:
        raise ContextError("LT007", "system context needs a reason")
    with transaction.atomic(using=using):
        _call(using, "SELECT ctx.enter_system(%s, %s)", [tenant_id, reason])
        with context._bind(tenant_id, None, "system", using):
            yield tenant_id


def resolve_tenant(slug: str, using: str = "default") -> uuid.UUID | None:
    with transaction.atomic(using=using):
        row = _call(using, "SELECT ctx.resolve_tenant(%s)", [slug])
    return row[0] if row else None
