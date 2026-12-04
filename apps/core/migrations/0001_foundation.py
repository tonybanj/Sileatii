"""Applies the security core SQL (db/sql/*.sql) in order, as edu_owner.

The SQL lives in plain files so it can be reviewed, linted and diffed as SQL
(and compared line by line with the AccrualPlus originals it was ported from).
"""

from pathlib import Path

from django.db import migrations

SQL_DIR = Path(__file__).resolve().parents[3] / "db" / "sql"
FILES = ["0001_foundation.sql", "0002_core_tables.sql", "0003_context.sql", "0004_rls.sql", "0005_audit.sql"]


def _sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.RunSQL(_sql(name), reverse_sql=migrations.RunSQL.noop) for name in FILES]
