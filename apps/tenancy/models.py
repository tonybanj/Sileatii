"""Tenancy tables (db/sql/0002). All tenant-owned models use the scoped manager."""

from django.db import models

from apps.core.ids import uuid7
from apps.core.managers import TenantOwnedModel


class Tenant(models.Model):
    id = models.UUIDField(primary_key=True)
    slug = models.TextField()
    name = models.TextField()
    kind = models.TextField()
    status = models.TextField()
    isolation_tier = models.TextField()
    data_region = models.TextField()
    trial_ends_on = models.DateField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'core"."tenants'


class Membership(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7)
    user_id = models.UUIDField()
    kind = models.TextField()
    status = models.TextField(default="invited")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = 'core"."memberships'


class School(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7)
    name = models.TextField()
    school_type = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = 'core"."schools'


class Campus(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7)
    school_id = models.UUIDField()
    name = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = 'core"."campuses'
