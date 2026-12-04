"""Phase 2 Step 1: the core ledger (db/sql/0006_ledger.sql), ported from AccrualPlus."""

from pathlib import Path

from django.db import migrations

SQL = (Path(__file__).resolve().parents[3] / "db" / "sql" / "0006_ledger.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("core", "0002_initial")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
