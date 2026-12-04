"""Core tables (created by db/sql/0002_core_tables.sql; Django does not manage them)."""

from django.db import models

from .ids import uuid7
from .managers import TenantOwnedModel


class Outbox(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7)
    topic = models.TextField()
    payload = models.JSONField()
    status = models.TextField(default="pending")
    attempts = models.IntegerField(default=0)
    available_at = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True)
    last_error = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = 'core"."outbox'


class NumberingSeries(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7)
    key = models.TextField()
    prefix = models.TextField(default="")
    pad = models.IntegerField(default=5)
    next_value = models.BigIntegerField(default=1)
    gap_free = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = 'core"."numbering_series'
