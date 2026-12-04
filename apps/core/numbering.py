"""Human-facing document numbers per tenant (ADR-0009)."""

from django.db import connections

from .context import current_db_alias, current_tenant_id
from .errors import ContextError


def next_number(key: str, using: str | None = None) -> str:
    """Take the next number in a series. Row-locked, so concurrent callers never collide.

    Gap-free series must be called inside the same transaction as the document they
    number: if that transaction rolls back, so does the number.
    """
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise ContextError("LT001")
    with connections[using or current_db_alias() or "default"].cursor() as cur:
        cur.execute(
            """UPDATE core.numbering_series
                  SET next_value = next_value + 1
                WHERE tenant_id = %s AND key = %s
            RETURNING prefix, pad, next_value - 1""",
            [tenant_id, key],
        )
        row = cur.fetchone()
    if row is None:
        raise LookupError(f"numbering series {key!r} is not configured")
    prefix, pad, value = row
    return f"{prefix}{value:0{pad}d}"
