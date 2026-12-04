"""Identity tables (db/sql/0002). Secrets (password_hash, token_hash, key_hash) are
not mapped here: the runtime roles have no privilege to read them."""

from django.db import models


class User(models.Model):
    id = models.UUIDField(primary_key=True)
    email = models.TextField(null=True)
    phone_e164 = models.TextField(null=True)
    full_name = models.TextField()
    status = models.TextField()
    is_platform_staff = models.BooleanField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'core"."users'


class Session(models.Model):
    id = models.UUIDField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.DO_NOTHING, db_constraint=False)
    stage = models.TextField()
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    idle_expires_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = 'core"."sessions'
