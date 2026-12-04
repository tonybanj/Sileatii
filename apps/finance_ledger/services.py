"""Ledger services (ADR-0007). The only way Python code touches the books.

Every function runs inside an already-entered signed context (web request or
system job) and writes on that context's connection. Posting itself is done by
the database (ledger.post_entry as edu_ledger_writer): these services build
drafts, call the database functions and audit what happened. They never compute
a balance or mark anything posted themselves.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.db import DatabaseError, connections, transaction

from apps.audit.services import record
from apps.core.context import current_db_alias, current_tenant_id
from apps.core.errors import ContextError, sqlstate_of, translate

TEMPLATE_DIR = Path(__file__).resolve().parent / "coa"

LEDGER_CODES = {
    "LG001": "posting path violation",
    "LG002": "posted entries are immutable",
    "LG003": "account rule violated",
    "LG004": "base currency mismatch",
    "LG005": "no accounting period contains the date",
    "LG006": "period is locked",
    "LG007": "invalid line",
    "LG008": "entry does not balance",
    "LG010": "no exchange rate",
}


class LedgerError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class Line:
    """One journal line. Amounts must be Decimal (or str): never float (ADR-0005)."""

    account: str  # account code ("4000") or role key ("tuition_income")
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    currency: str = "NGN"
    rate: Decimal | None = None
    dimensions: dict = field(default_factory=dict)
    description: str | None = None

    def __post_init__(self):
        for name in ("debit", "credit", "rate"):
            value = getattr(self, name)
            if isinstance(value, float):
                raise TypeError(f"{name} must be Decimal or str, never float")
            if value is not None and not isinstance(value, Decimal):
                object.__setattr__(self, name, Decimal(str(value)))


def _cursor():
    return connections[current_db_alias() or "default"].cursor()


def _tenant() -> uuid.UUID:
    tenant_id = current_tenant_id()
    if tenant_id is None:
        raise ContextError("LT001")
    return tenant_id


def _run(sql: str, params=None, *, fetch: str | None = "one"):
    """Execute in a savepoint so a refused statement leaves the caller's transaction usable."""
    try:
        with transaction.atomic(using=current_db_alias() or "default"), _cursor() as cur:
            cur.execute(sql, params)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
            return None
    except DatabaseError as exc:
        code = sqlstate_of(exc)
        if code in LEDGER_CODES:
            raise LedgerError(code, str(exc.__cause__ or exc).splitlines()[0]) from exc
        err = translate(exc)
        if err:
            raise err from exc
        raise


# ---------------------------------------------------------------- chart templates
def load_template(template_id: str) -> dict:
    path = TEMPLATE_DIR / f"{template_id}.json"
    if not path.is_file() or path.parent != TEMPLATE_DIR:
        raise LookupError(f"unknown chart of accounts template {template_id!r}")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- setting up the books
def setup_books(
    *,
    legal_name: str,
    fiscal_year: tuple[str, date, date],
    school_id: uuid.UUID | None = None,
    code: str = "MAIN",
    base_currency: str = "NGN",
    template: str = "NG-SCHOOL.2026.1",
    allow_draft_template: bool = False,
    journal_prefix: str = "JV-",
) -> uuid.UUID:
    """Create an accounting entity with its chart, dimensions, journal series and first fiscal year.

    A template still under review (status 'draft') is refused unless explicitly allowed: that is for
    demo and test books only. A real school's books need a signed-off template.
    """
    tenant_id = _tenant()
    tpl = load_template(template)
    if tpl["review"]["status"] != "approved" and not allow_draft_template:
        raise LedgerError("LG003", f"template {template} is {tpl['review']['status']}: not approved for real books")

    (entity_id,) = _run(
        "INSERT INTO ledger.entities (tenant_id, school_id, code, legal_name, country, base_currency, framework, "
        "coa_template) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        [tenant_id, school_id, code, legal_name, tpl["country"], base_currency, tpl["framework"], template],
    )
    with _cursor() as cur:
        cur.executemany(
            "INSERT INTO ledger.accounts (tenant_id, entity_id, code, name, type, subtype, is_postable, currency_code, "
            "is_monetary, is_control, system_role, role_key, cash_flow_tag) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                [
                    tenant_id,
                    entity_id,
                    a["code"],
                    a["name"],
                    a["type"],
                    a["subtype"],
                    a.get("is_postable", True),
                    a.get("currency_code"),
                    a.get("is_monetary", False),
                    a.get("is_control", False),
                    a.get("system_role"),
                    a.get("role_key"),
                    a.get("cash_flow_tag"),
                ]
                for a in tpl["accounts"]
            ],
        )
        for dim in tpl.get("dimensions", []):
            cur.execute(
                "INSERT INTO ledger.dimensions (tenant_id, key, name) VALUES (%s, %s, %s) "
                "ON CONFLICT (tenant_id, key) DO NOTHING",
                [tenant_id, dim["key"], dim["name"]],
            )
        cur.execute(
            "INSERT INTO core.numbering_series (tenant_id, key, prefix, pad, gap_free) VALUES (%s, %s, %s, 6, true)",
            [tenant_id, f"ledger.journal:{entity_id}", journal_prefix],
        )
    fy_name, fy_start, fy_end = fiscal_year
    _run("SELECT ledger.create_fiscal_year(%s, %s, %s, %s)", [entity_id, fy_name, fy_start, fy_end])
    record(
        "ledger.books.set_up",
        resource_type="ledger_entity",
        resource_id=entity_id,
        after={
            "legal_name": legal_name,
            "template": template,
            "base_currency": base_currency,
            "fiscal_year": fy_name,
            "accounts": len(tpl["accounts"]),
        },
    )
    return entity_id


def open_fiscal_year(entity_id: uuid.UUID, name: str, start: date, end: date) -> uuid.UUID:
    (fy,) = _run("SELECT ledger.create_fiscal_year(%s, %s, %s, %s)", [entity_id, name, start, end])
    record(
        "ledger.fiscal_year.opened",
        resource_type="fiscal_year",
        resource_id=fy,
        after={"entity_id": str(entity_id), "name": name, "start": start, "end": end},
    )
    return fy


# ---------------------------------------------------------------- journals
def draft_entry(
    entity_id: uuid.UUID,
    entry_date: date,
    description: str,
    lines: list[Line],
    *,
    kind: str = "manual",
    source: tuple[str, uuid.UUID] | None = None,
    idempotency_key: str | None = None,
) -> uuid.UUID:
    tenant_id = _tenant()
    if not lines:
        raise LedgerError("LG008", "a journal entry needs at least two lines")
    source_type, source_id = source if source else (None, None)
    row = _run(
        "INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, kind, description, source_type, "
        "source_id, idempotency_key, base_currency) "
        "SELECT %s, id, %s, %s, %s, %s, %s, %s, base_currency FROM ledger.entities WHERE id = %s RETURNING id",
        [tenant_id, entry_date, kind, description, source_type, source_id, idempotency_key, entity_id],
    )
    if row is None:  # unknown books, or another school's (invisible under RLS): same answer either way
        raise LedgerError("LG007", "no such books")
    (entry_id,) = row
    for n, line in enumerate(lines, start=1):
        row = _run(
            "SELECT id FROM ledger.accounts WHERE entity_id = %s AND (code = %s OR role_key = %s)",
            [entity_id, line.account, line.account],
        )
        if row is None:
            raise LedgerError("LG007", f"line {n}: no account {line.account!r} in these books")
        _run(
            "INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, description, "
            "currency_code, debit, credit, fx_rate, dimensions) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)",
            [
                tenant_id,
                entity_id,
                entry_id,
                n,
                row[0],
                line.description,
                line.currency,
                line.debit,
                line.credit,
                line.rate,
                json.dumps({k: str(v) for k, v in line.dimensions.items()}),
            ],
            fetch=None,
        )
    return entry_id


def post(entry_id: uuid.UUID, *, lock_override_reason: str | None = None) -> str:
    (number,) = _run("SELECT ledger.post_entry(%s, %s)", [entry_id, lock_override_reason])
    record(
        "ledger.journal.posted",
        resource_type="journal_entry",
        resource_id=entry_id,
        after={"number": number, "lock_override_reason": lock_override_reason},
    )
    return number


def record_journal(entity_id, entry_date, description, lines, **kwargs) -> tuple[uuid.UUID, str]:
    """Draft and post in one step (one transaction with the caller)."""
    override = kwargs.pop("lock_override_reason", None)
    entry_id = draft_entry(entity_id, entry_date, description, lines, **kwargs)
    return entry_id, post(entry_id, lock_override_reason=override)


def reverse(entry_id: uuid.UUID, on: date, reason: str, *, lock_override_reason: str | None = None) -> uuid.UUID:
    (new_id,) = _run("SELECT ledger.reverse_entry(%s, %s, %s, %s)", [entry_id, on, reason, lock_override_reason])
    record(
        "ledger.journal.reversed",
        resource_type="journal_entry",
        resource_id=entry_id,
        after={"reversal_entry_id": str(new_id), "date": on, "reason": reason},
    )
    return new_id


def revalue(entity_id: uuid.UUID, as_of: date) -> uuid.UUID | None:
    (entry_id,) = _run("SELECT ledger.revalue(%s, %s)", [entity_id, as_of])
    if entry_id is not None:
        record(
            "ledger.revaluation.posted",
            resource_type="journal_entry",
            resource_id=entry_id,
            after={"entity_id": str(entity_id), "as_of": as_of},
        )
    return entry_id


# ---------------------------------------------------------------- periods and year end
LOCK_STATES = ("open", "soft_locked", "hard_locked")


def set_period_lock(period_id: uuid.UUID, state: str, *, reason: str) -> None:
    if state not in LOCK_STATES:
        raise ValueError(f"lock state must be one of {LOCK_STATES}")
    if not reason or len(reason.strip()) < 3:
        raise LedgerError("LG006", "changing a period lock needs a reason")
    before = _run("SELECT lock_state FROM ledger.periods WHERE id = %s FOR UPDATE", [period_id])
    if before is None:
        raise ContextError("LT003")
    _run("UPDATE ledger.periods SET lock_state = %s WHERE id = %s", [state, period_id], fetch=None)
    record(
        "ledger.period.lock_changed",
        resource_type="period",
        resource_id=period_id,
        before={"lock_state": before[0]},
        after={"lock_state": state},
        metadata={"reason": reason},
    )


def close_year(entity_id: uuid.UUID, fiscal_year_id: uuid.UUID) -> tuple[uuid.UUID, str] | None:
    """Post the year-end closing entry (02-periods-and-close §4): clear income and expense to the
    accumulated fund in the year's closing period. An ordinary, balanced, reversible journal."""
    fy = _run(
        "SELECT name, start_date, end_date, status FROM ledger.fiscal_years WHERE id = %s AND entity_id = %s",
        [fiscal_year_id, entity_id],
    )
    if fy is None:
        raise ContextError("LT003")
    name, start, end, status = fy
    if status == "closed":
        raise LedgerError("LG001", f"{name} is already closed")
    rows = _run(
        "SELECT code, type, closing FROM ledger.trial_balance(%s, %s, %s) WHERE type IN ('income','expense')",
        [entity_id, start, end],
        fetch="all",
    )
    lines, surplus = [], Decimal("0")
    for code, _type, balance in rows:
        if balance == 0:
            continue
        # balance is debit-positive; clear it with the opposite side
        lines.append(
            Line(code, debit=-balance if balance < 0 else Decimal("0"), credit=balance if balance > 0 else Decimal("0"))
        )
        surplus -= balance
    if not lines:
        return None
    retained = _run(
        "SELECT code FROM ledger.accounts WHERE entity_id = %s AND system_role = 'retained_earnings'", [entity_id]
    )
    if retained is None:
        raise LedgerError("LG007", "these books have no retained earnings account")
    lines.append(
        Line(
            retained[0],
            credit=surplus if surplus > 0 else Decimal("0"),
            debit=-surplus if surplus < 0 else Decimal("0"),
        )
    )
    entry_id, number = record_journal(entity_id, end, f"Close {name} to accumulated fund", lines, kind="closing")
    _run(
        "UPDATE ledger.fiscal_years SET status = 'closed', closed_at = now(), closed_by = ctx.current_user_id() "
        "WHERE id = %s",
        [fiscal_year_id],
        fetch=None,
    )
    record(
        "ledger.fiscal_year.closed",
        resource_type="fiscal_year",
        resource_id=fiscal_year_id,
        after={"closing_entry": number, "surplus": surplus},
    )
    return entry_id, number


# ---------------------------------------------------------------- reads
def trial_balance(entity_id, start: date, end: date, *, include_closing: bool = False) -> list[dict]:
    rows = _run(
        "SELECT code, name, type, opening, debit, credit, closing FROM ledger.trial_balance(%s, %s, %s, %s)",
        [entity_id, start, end, include_closing],
        fetch="all",
    )
    keys = ("code", "name", "type", "opening", "debit", "credit", "closing")
    return [dict(zip(keys, r, strict=True)) for r in rows]


def check_balances(entity_id) -> list[str]:
    return [r[0] for r in _run("SELECT problem FROM ledger.check_balances(%s)", [entity_id], fetch="all")]


def account_balance(entity_id, account: str) -> Decimal:
    (value,) = _run(
        "SELECT coalesce(sum(b.base_debit - b.base_credit), 0) FROM ledger.period_balances b "
        "JOIN ledger.accounts a ON a.id = b.account_id WHERE a.entity_id = %s AND (a.code = %s OR a.role_key = %s)",
        [entity_id, account, account],
    )
    return value
