"""Request-scoped context held in Python (layer 2 of tenant isolation).

The database holds the authoritative, signed context (ADR-0003). This module
mirrors it in contextvars so the ORM layer can also scope queries and fail
closed if code runs without a tenant. Never set these directly from request
data: only `apps.core.db` sets them, right after the database accepted the
credential.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RequestMeta:
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ip: str | None = None
    user_agent: str | None = None


_tenant_id: ContextVar[uuid.UUID | None] = ContextVar("tenant_id", default=None)
_user_id: ContextVar[uuid.UUID | None] = ContextVar("user_id", default=None)
_actor_kind: ContextVar[str] = ContextVar("actor_kind", default="anonymous")
_meta: ContextVar[RequestMeta | None] = ContextVar("request_meta", default=None)
_db_alias: ContextVar[str | None] = ContextVar("db_alias", default=None)


def current_tenant_id() -> uuid.UUID | None:
    return _tenant_id.get()


def current_user_id() -> uuid.UUID | None:
    return _user_id.get()


def current_actor_kind() -> str:
    return _actor_kind.get()


def current_db_alias() -> str | None:
    """The connection that holds the signed context. ORM queries must run on it."""
    return _db_alias.get()


def request_meta() -> RequestMeta:
    return _meta.get() or RequestMeta()


@contextmanager
def bind_request_meta(meta: RequestMeta):
    token = _meta.set(meta)
    try:
        yield meta
    finally:
        _meta.reset(token)


@contextmanager
def _bind(tenant_id, user_id, actor_kind, alias):
    tokens = (_tenant_id.set(tenant_id), _user_id.set(user_id), _actor_kind.set(actor_kind), _db_alias.set(alias))
    try:
        yield
    finally:
        for var, token in zip((_tenant_id, _user_id, _actor_kind, _db_alias), tokens, strict=True):
            var.reset(token)
