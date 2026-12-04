"""Audit service (ADR-0006). Every write in a `services.py` calls `record()`.

The database chooses the sequence, the previous hash and the actor (from the
signed context). Python only supplies what happened.
"""

from __future__ import annotations

import json

from django.core.serializers.json import DjangoJSONEncoder
from django.db import connections

from apps.core.context import current_db_alias, current_tenant_id, request_meta
from apps.core.errors import ContextError, translate


def _json(value):
    return None if value is None else json.dumps(value, cls=DjangoJSONEncoder, sort_keys=True)


def record(
    action: str,
    *,
    resource_type: str | None = None,
    resource_id: str | None = None,
    before: dict | None = None,
    after: dict | None = None,
    metadata: dict | None = None,
    device_id: str | None = None,
    using: str | None = None,
) -> int:
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise ContextError("LT001")
    meta = request_meta()
    try:
        with connections[using or current_db_alias() or "default"].cursor() as cur:
            cur.execute(
                "SELECT audit.append(%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s::inet, %s, %s, %s::jsonb)",
                [
                    tenant_id,
                    action,
                    resource_type,
                    None if resource_id is None else str(resource_id),
                    _json(before),
                    _json(after),
                    meta.request_id,
                    meta.ip,
                    meta.user_agent,
                    device_id,
                    _json(metadata or {}),
                ],
            )
            return cur.fetchone()[0]
    except Exception as exc:
        err = translate(exc)
        if err:
            raise err from exc
        raise


def verify_chain(using: str | None = None) -> dict:
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise ContextError("LT001")
    with connections[using or current_db_alias() or "default"].cursor() as cur:
        cur.execute("SELECT ok, checked, first_bad_seq FROM audit.verify_chain(%s)", [tenant_id])
        ok, checked, first_bad = cur.fetchone()
    return {"ok": ok, "checked": checked, "first_bad_seq": first_bad}
