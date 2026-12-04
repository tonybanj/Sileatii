"""Tenant-scoped ORM managers (layer 2 of tenant isolation).

RLS in the database is the real guarantee. This layer exists so a missing
context is caught in Python too, and so queries carry an explicit tenant filter
(which also helps the planner use the tenant indexes).
"""

from django.db import models

from .context import current_tenant_id
from .errors import ContextError


class TenantScopedQuerySet(models.QuerySet):
    pass


class TenantScopedManager(models.Manager.from_queryset(TenantScopedQuerySet)):
    def get_queryset(self):
        tenant_id = current_tenant_id()
        if tenant_id is None:
            raise ContextError("LT001")
        return super().get_queryset().filter(tenant_id=tenant_id)

    def create(self, **kwargs):
        tenant_id = current_tenant_id()
        if tenant_id is None:
            raise ContextError("LT001")
        if kwargs.setdefault("tenant_id", tenant_id) != tenant_id:
            raise ContextError("LT003", "cannot create a row for another tenant")
        return super().create(**kwargs)


class TenantOwnedModel(models.Model):
    """Base for every tenant-owned table: `objects` is always scoped."""

    tenant_id = models.UUIDField()

    objects = TenantScopedManager()

    class Meta:
        abstract = True
