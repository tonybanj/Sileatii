"""Ledger engine scenarios — a line-by-line port of AccrualPlus
docs/architecture/phase-1/schema/tests/ledger_test.sql (Group A of 06-golden-scenarios).

Everything that touches the books runs as edu_worker inside one tenant's
system context, under row-level security, exactly as background posting will.
The tests run in file order and share one set of books, like the original.
Same figures, same expected error codes.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal

import psycopg
import pytest

pytestmark = pytest.mark.ledger

A = uuid.UUID("00000000-0000-7000-8000-00000000000a")
B = uuid.UUID("00000000-0000-7000-8000-00000000000b")
EA = uuid.UUID("00000000-0000-7000-8000-0000000000ea")
EA2 = uuid.UUID("00000000-0000-7000-8000-0000000000e2")
EB = uuid.UUID("00000000-0000-7000-8000-0000000000eb")
DIM = uuid.UUID("00000000-0000-7000-8000-0000000000d1")
DEPT = uuid.UUID("00000000-0000-7000-8000-0000000000d2")

ids: dict[str, uuid.UUID] = {}

ACCOUNTS = [
    # tenant, entity, code, name, type, subtype, postable, currency, monetary, control, system_role, status
    (A, EA, "1000", "Cash at bank (NGN)", "asset", "bank", True, None, False, False, None, "active"),
    (A, EA, "1010", "Domiciliary account (USD)", "asset", "bank", True, "USD", True, False, None, "active"),
    (A, EA, "1100", "Fees receivable", "asset", "receivable", True, None, True, True, None, "active"),
    (A, EA, "1900", "Other assets", "asset", "heading", False, None, False, False, None, "active"),
    (A, EA, "1950", "Old petty cash", "asset", "cash", True, None, False, False, None, "archived"),
    (A, EA, "3000", "Proprietor's capital", "equity", "capital", True, None, False, False, None, "active"),
    (
        A,
        EA,
        "3900",
        "Retained earnings",
        "equity",
        "retained_earnings",
        True,
        None,
        False,
        False,
        "retained_earnings",
        "active",
    ),
    (A, EA, "4000", "Tuition fees", "income", "revenue", True, None, False, False, None, "active"),
    (A, EA, "6000", "Rent", "expense", "overhead", True, None, False, False, None, "active"),
    (
        A,
        EA,
        "7900",
        "Unrealised exchange differences",
        "expense",
        "fx",
        True,
        None,
        False,
        False,
        "fx_unrealised",
        "active",
    ),
    (A, EA, "7950", "Rounding", "expense", "rounding", True, None, False, False, "rounding", "active"),
    (A, EA2, "1000", "Cash at bank", "asset", "bank", True, None, False, False, None, "active"),
    (B, EB, "1000", "Cash at bank", "asset", "bank", True, None, False, False, None, "active"),
    (B, EB, "3000", "Proprietor's capital", "equity", "capital", True, None, False, False, None, "active"),
]


@pytest.fixture(scope="module")
def books(su):
    """The AccrualPlus fixture, as superuser (setup only)."""
    su.execute(
        "INSERT INTO core.tenants (id, slug, name, kind, status) VALUES "
        "(%s, %s, 'Adaeze Schools', 'school_group', 'active'), "
        "(%s, %s, 'Brightline Academy', 'school_group', 'active')",
        [A, f"p2a-{uuid.uuid4().hex[:6]}", B, f"p2b-{uuid.uuid4().hex[:6]}"],
    )
    su.execute(
        "INSERT INTO ledger.entities (id, tenant_id, code, legal_name, base_currency) VALUES "
        "(%s, %s, 'MAIN', 'Adaeze College Ltd', 'NGN'), (%s, %s, 'SUB', 'Adaeze Primary Ltd', 'NGN'), "
        "(%s, %s, 'MAIN', 'Brightline Academy Ltd', 'NGN')",
        [EA, A, EA2, A, EB, B],
    )
    for tenant, entity in ((A, EA), (B, EB)):
        su.execute(
            "INSERT INTO core.numbering_series (tenant_id, key, prefix, pad, gap_free) VALUES (%s, %s, 'JE-', 5, true)",
            [tenant, f"ledger.journal:{entity}"],
        )
    with su.cursor() as cur:
        cur.executemany(
            "INSERT INTO ledger.accounts (tenant_id, entity_id, code, name, type, subtype, is_postable, currency_code, "
            "is_monetary, is_control, system_role, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            ACCOUNTS,
        )
    for tenant, entity in ((A, EA), (B, EB)):
        fy = su.execute(
            "INSERT INTO ledger.fiscal_years (tenant_id, entity_id, name, start_date, end_date) "
            "VALUES (%s, %s, 'FY2026', '2026-01-01', '2026-12-31') RETURNING id",
            [tenant, entity],
        ).fetchone()[0]
        su.execute(
            """INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, start_date, end_date)
                      SELECT %s, %s, %s, m, to_char(make_date(2026, m, 1), 'YYYY-MM'),
                             make_date(2026, m, 1), (make_date(2026, m, 1) + interval '1 month - 1 day')::date
                        FROM generate_series(1, 12) m""",
            [tenant, entity, fy],
        )
        su.execute(
            "INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, kind, "
            "start_date, end_date) VALUES (%s, %s, %s, 13, '2026-close', 'closing', '2026-12-31', '2026-12-31')",
            [tenant, entity, fy],
        )
    su.execute(
        "INSERT INTO ledger.dimensions (id, tenant_id, key, name) VALUES (%s, %s, 'department', 'Department')", [DIM, A]
    )
    su.execute(
        "INSERT INTO ledger.dimension_values (id, tenant_id, dimension_id, code, name) "
        "VALUES (%s, %s, %s, 'OPS', 'Operations')",
        [DEPT, A, DIM],
    )
    # Shared provider rates (illustrative numbers, not real market rates).
    su.execute(
        "INSERT INTO ledger.fx_rates (tenant_id, from_currency, to_currency, rate_date, rate_type, rate, source) "
        "VALUES (NULL,'USD','NGN','2026-01-10','spot',1537.455,'test'), "
        "(NULL,'USD','NGN','2026-01-31','closing',1600,'test'), "
        "(NULL,'NGN','GBP','2026-01-10','spot',0.0005,'test')"
    )
    yield
    ids.clear()


@pytest.fixture
def worker(connect, books):
    """A worker connection inside tenant A's system context. Commits at the end (like the SQL groups)."""
    conn = connect("edu_worker")

    def enter(tenant=A):
        conn.execute("SELECT ctx.enter_system(%s, 'ledger test')", [tenant])
        return conn

    yield enter
    if conn.info.transaction_status == psycopg.pq.TransactionStatus.INTRANS:
        conn.commit()


def draft(conn, entity, date, desc, lines, kind="manual") -> uuid.UUID:
    entry = conn.execute(
        """INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, kind, description, base_currency)
           SELECT ctx.require_tenant_id(), id, %s, %s, %s, base_currency FROM ledger.entities WHERE id = %s
           RETURNING id""",
        [date, kind, desc, entity],
    ).fetchone()[0]
    conn.execute(
        """INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, currency_code,
                                            debit, credit, fx_rate, dimensions)
           SELECT ctx.require_tenant_id(), %(e)s, %(id)s, n,
                  (SELECT id FROM ledger.accounts WHERE entity_id = %(e)s AND code = l->>'a'),
                  coalesce(l->>'ccy', 'NGN'), coalesce((l->>'dr')::numeric, 0), coalesce((l->>'cr')::numeric, 0),
                  (l->>'rate')::numeric, coalesce(l->'dims', '{}'::jsonb)
             FROM jsonb_array_elements(%(lines)s::jsonb) WITH ORDINALITY x(l, n)""",
        {"e": entity, "id": entry, "lines": json.dumps(lines)},
    )
    return entry


def post(conn, entry, reason=None) -> str:
    return conn.execute("SELECT ledger.post_entry(%s, %s)", [entry, reason]).fetchone()[0]


def bal(conn, entity, code) -> Decimal:
    return conn.execute(
        """SELECT coalesce(sum(b.base_debit - b.base_credit), 0) FROM ledger.period_balances b
             JOIN ledger.accounts a ON a.id = b.account_id WHERE a.entity_id = %s AND a.code = %s""",
        [entity, code],
    ).fetchone()[0]


def one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def err(conn, state, fn):
    """Run fn inside a savepoint and assert it fails with this SQLSTATE; the outer transaction carries on."""
    with pytest.raises(psycopg.Error) as exc, conn.transaction():
        fn()
    assert exc.value.sqlstate == state, f"expected {state}, got {exc.value.sqlstate}: {exc.value}"


# ============================================================ 1. posting
def test_1_balanced_entry_posts(worker):
    c = worker()
    ids["capital"] = draft(
        c,
        EA,
        "2026-01-05",
        "Proprietor's capital paid in",
        [{"a": "1000", "dr": 1000000}, {"a": "3000", "cr": 1000000}],
    )
    assert post(c, ids["capital"]) == "JE-00001"
    status, total, posted_at, period = c.execute(
        "SELECT status, total_base, posted_at, p.name FROM ledger.journal_entries e "
        "JOIN ledger.periods p ON p.id = e.period_id WHERE e.id = %s",
        [ids["capital"]],
    ).fetchone()
    assert (status, total, period) == ("posted", Decimal("1000000"), "2026-01") and posted_at is not None
    assert bal(c, EA, "1000") == 1000000 and bal(c, EA, "3000") == -1000000
    err(c, "LG001", lambda: post(c, ids["capital"]))


def test_1_refusals(worker):
    c = worker()
    err(
        c,
        "LG008",
        lambda: post(
            c, draft(c, EA, "2026-01-06", "Unbalanced", [{"a": "1000", "dr": 500}, {"a": "4000", "cr": 499.99}])
        ),
    )
    err(c, "LG008", lambda: post(c, draft(c, EA, "2026-01-06", "One line", [{"a": "1000", "dr": 500}])))
    err(
        c,
        "LG007",
        lambda: post(
            c,
            draft(
                c, EA, "2026-01-06", "Zero line", [{"a": "1000", "dr": 500}, {"a": "4000", "cr": 500}, {"a": "6000"}]
            ),
        ),
    )
    # USD 100 against USD 99 at a tiny rate is 0.10 against 0.10 in naira: balanced in base, still wrong.
    err(
        c,
        "LG008",
        lambda: post(
            c,
            draft(
                c,
                EA,
                "2026-01-06",
                "Out in dollars only",
                [
                    {"a": "1000", "dr": 100, "ccy": "USD", "rate": 0.001},
                    {"a": "4000", "cr": 99, "ccy": "USD", "rate": 0.001},
                ],
            ),
        ),
    )
    err(
        c,
        "23514",
        lambda: draft(
            c, EA, "2026-01-06", "Both sides", [{"a": "1000", "dr": 500, "cr": 500}, {"a": "4000", "cr": 500}]
        ),
    )


# ============================================================ 2. the only way in is post_entry
def test_2_only_post_entry_can_post(worker, su):
    c = worker()
    ids["d1"] = draft(c, EA, "2026-01-07", "Draft", [{"a": "1000", "dr": 10}, {"a": "4000", "cr": 9}])
    err(
        c,
        "LG001",
        lambda: c.execute(
            "UPDATE ledger.journal_entries SET status = 'posted', number = 'JE-99999', posted_at = now(), "
            "period_id = (SELECT id FROM ledger.periods WHERE name = '2026-01' AND entity_id = %s) WHERE id = %s",
            [EA, ids["d1"]],
        ),
    )
    err(
        c,
        "LG001",
        lambda: c.execute(
            "INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, description, base_currency, status, "
            "number, posted_at, period_id) SELECT tenant_id, entity_id, '2026-01-07', 'Forged', 'NGN', 'posted', "
            "'JE-77777', now(), id FROM ledger.periods WHERE name = '2026-01' AND entity_id = %s",
            [EA],
        ),
    )
    err(
        c,
        "LG001",
        lambda: c.execute(
            "INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, description, base_currency, kind, "
            "reverses_entry_id) SELECT tenant_id, entity_id, '2026-01-07', 'Forged reversal', 'NGN', 'reversal', id "
            "FROM ledger.journal_entries WHERE number = 'JE-00001' AND entity_id = %s",
            [EA],
        ),
    )
    err(
        c,
        "LG001",
        lambda: c.execute("UPDATE ledger.journal_entries SET kind = 'revaluation' WHERE id = %s", [ids["d1"]]),
    )
    err(
        c,
        "42501",
        lambda: c.execute(
            "INSERT INTO ledger.period_balances (tenant_id, entity_id, account_id, period_id, currency_code, base_debit) "
            "SELECT tenant_id, entity_id, id, (SELECT id FROM ledger.periods WHERE name = '2026-01' AND entity_id = a.entity_id), "
            "'NGN', 5 FROM ledger.accounts a WHERE code = '1000' AND entity_id = %s",
            [EA],
        ),
    )
    err(c, "42501", lambda: c.execute("UPDATE ledger.period_balances SET base_debit = base_debit + 1"))
    roles = ["edu_app", "edu_auth", "edu_worker", "edu_provisioner", "edu_runtime"]
    assert not su.execute(
        "SELECT bool_or(pg_has_role(r, 'edu_ledger_writer', 'MEMBER')) FROM unnest(%s::text[]) r", [roles]
    ).fetchone()[0]
    assert su.execute(
        "SELECT NOT rolcanlogin AND NOT rolsuper AND NOT rolbypassrls FROM pg_roles WHERE rolname = 'edu_ledger_writer'"
    ).fetchone()[0]


# ============================================================ 3. immutability
def test_3_posted_entries_are_immutable(worker):
    c = worker()
    q = "UPDATE ledger.journal_entries SET {} WHERE number = 'JE-00001' AND entity_id = %s"
    err(c, "LG002", lambda: c.execute(q.format("description = 'Edited'"), [EA]))
    err(c, "LG002", lambda: c.execute(q.format("entry_date = '2026-02-01'"), [EA]))
    err(
        c,
        "LG002",
        lambda: c.execute(q.format("status = 'draft', number = NULL, posted_at = NULL, period_id = NULL"), [EA]),
    )
    err(
        c,
        "LG002",
        lambda: c.execute(
            "UPDATE ledger.journal_entries e SET reversed_by_entry_id = e.id WHERE number = 'JE-00001' AND entity_id = %s",
            [EA],
        ),
    )
    err(
        c,
        "LG002",
        lambda: c.execute(
            "UPDATE ledger.journal_lines SET debit = 2000000, base_debit = 2000000 WHERE debit = 1000000"
        ),
    )
    err(c, "LG002", lambda: c.execute("DELETE FROM ledger.journal_lines WHERE debit = 1000000"))
    err(
        c,
        "LG002",
        lambda: c.execute(
            "INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, currency_code, debit) "
            "SELECT tenant_id, entity_id, entry_id, 9, account_id, 'NGN', 1 FROM ledger.journal_lines WHERE debit = 1000000"
        ),
    )
    err(c, "42501", lambda: c.execute("DELETE FROM ledger.journal_entries WHERE number = 'JE-00001'"))
    err(c, "42501", lambda: c.execute("TRUNCATE ledger.journal_lines"))


# ============================================================ 4. periods and locks
def test_4_periods_and_locks(worker):
    c = worker()
    c.execute("UPDATE ledger.periods SET lock_state = 'soft_locked' WHERE name = '2026-02' AND entity_id = %s", [EA])
    c.execute("UPDATE ledger.periods SET lock_state = 'hard_locked' WHERE name = '2026-03' AND entity_id = %s", [EA])
    rent = [{"a": "6000", "dr": 120000}, {"a": "1000", "cr": 120000}]
    err(c, "LG006", lambda: post(c, draft(c, EA, "2026-02-10", "Rent", rent)))
    ids["rent"] = draft(
        c,
        EA,
        "2026-02-10",
        "Rent, February",
        [{"a": "6000", "dr": 120000, "dims": {"department": str(DEPT)}}, {"a": "1000", "cr": 120000}],
    )
    assert post(c, ids["rent"], "Landlord invoice arrived late") == "JE-00002"  # failed attempts used no number
    assert (
        one(c, "SELECT lock_override_reason FROM ledger.journal_entries WHERE id = %s", [ids["rent"]])
        == "Landlord invoice arrived late"
    )
    err(c, "LG006", lambda: post(c, draft(c, EA, "2026-03-10", "Rent", rent), "please"))
    err(c, "LG005", lambda: post(c, draft(c, EA, "2027-01-10", "Rent", rent)))
    err(
        c,
        "23P01",
        lambda: c.execute(
            "INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, start_date, end_date) "
            "SELECT tenant_id, entity_id, id, 20, 'overlap', '2026-06-15', '2026-07-15' FROM ledger.fiscal_years "
            "WHERE entity_id = %s",
            [EA],
        ),
    )
    # Sileatii addition: a hard lock reopens to soft, never straight to open.
    err(
        c,
        "LG006",
        lambda: c.execute(
            "UPDATE ledger.periods SET lock_state = 'open' WHERE name = '2026-03' AND entity_id = %s", [EA]
        ),
    )


# ============================================================ 5. accounts and dimensions
def test_5_accounts_and_dimensions(worker):
    c = worker()
    for code, why in (("1950", "archived"), ("1900", "heading")):
        err(
            c,
            "LG007",
            lambda code=code, why=why: post(
                c, draft(c, EA, "2026-01-08", why, [{"a": code, "dr": 10}, {"a": "1000", "cr": 10}])
            ),
        )
    err(
        c,
        "LG007",
        lambda: post(c, draft(c, EA, "2026-01-08", "control", [{"a": "1100", "dr": 10}, {"a": "4000", "cr": 10}])),
    )
    err(
        c,
        "LG007",
        lambda: post(c, draft(c, EA, "2026-01-08", "usd only", [{"a": "1010", "dr": 10}, {"a": "4000", "cr": 10}])),
    )
    err(
        c,
        "LG007",
        lambda: post(
            c,
            draft(
                c,
                EA,
                "2026-01-08",
                "bad dim",
                [{"a": "6000", "dr": 10, "dims": {"department": str(uuid.uuid4())}}, {"a": "1000", "cr": 10}],
            ),
        ),
    )
    err(
        c,
        "23503",
        lambda: c.execute(
            "INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, currency_code, debit) "
            "SELECT e.tenant_id, e.entity_id, e.id, 3, (SELECT id FROM ledger.accounts WHERE entity_id = %s), 'NGN', 1 "
            "FROM ledger.journal_entries e WHERE e.id = %s",
            [EA2, ids["d1"]],
        ),
    )
    assert one(
        c,
        "SELECT dimensions->>'department' FROM ledger.general_ledger WHERE number = 'JE-00002' "
        "AND entity_id = %s AND base_debit > 0",
        [EA],
    ) == str(DEPT)
    err(
        c,
        "LG003",
        lambda: c.execute("UPDATE ledger.accounts SET type = 'liability' WHERE code = '1000' AND entity_id = %s", [EA]),
    )
    err(c, "LG003", lambda: c.execute("UPDATE ledger.accounts SET status = 'archived' WHERE code = '7950'"))
    err(c, "42501", lambda: c.execute("DELETE FROM ledger.accounts WHERE code = '1950'"))


# ============================================================ 6. foreign currency
def test_6_foreign_currency(worker):
    c = worker()
    ids["usd"] = draft(
        c,
        EA,
        "2026-01-12",
        "Fees from a diaspora parent in USD",
        [
            {"a": "1010", "dr": 100, "ccy": "USD"},
            {"a": "4000", "cr": 33.33, "ccy": "USD"},
            {"a": "4000", "cr": 33.33, "ccy": "USD"},
            {"a": "4000", "cr": 33.34, "ccy": "USD"},
        ],
    )
    assert post(c, ids["usd"]) == "JE-00003"
    assert one(
        c,
        "SELECT bool_and(fx_rate = 1537.455) FROM ledger.journal_lines WHERE entry_id = %s AND currency_code = 'USD'",
        [ids["usd"]],
    )
    assert one(
        c, "SELECT base_debit FROM ledger.journal_lines WHERE entry_id = %s AND line_no = 1", [ids["usd"]]
    ) == Decimal("153745.50")
    code, amount, ccy = c.execute(
        "SELECT a.code, l.base_debit, l.currency_code FROM ledger.journal_lines l JOIN ledger.accounts a "
        "ON a.id = l.account_id WHERE l.entry_id = %s AND l.line_no = 5",
        [ids["usd"]],
    ).fetchone()
    assert (code, amount, ccy) == ("7950", Decimal("0.01"), "NGN")  # the one kobo goes to rounding
    assert one(
        c, "SELECT sum(base_debit) = sum(base_credit) FROM ledger.journal_lines WHERE entry_id = %s", [ids["usd"]]
    )
    usd100 = [{"a": "1010", "dr": 100, "ccy": "USD"}, {"a": "4000", "cr": 100, "ccy": "USD"}]
    err(c, "LG010", lambda: post(c, draft(c, EA, "2026-01-25", "Stale rate", usd100)))
    err(
        c,
        "LG010",
        lambda: post(
            c,
            draft(
                c,
                EA,
                "2026-01-12",
                "No rate",
                [{"a": "1000", "dr": 100, "ccy": "EUR"}, {"a": "4000", "cr": 100, "ccy": "EUR"}],
            ),
        ),
    )
    assert one(c, "SELECT ledger.rate('GBP', 'NGN', '2026-01-12')") == 2000
    c.execute(
        "INSERT INTO ledger.fx_rates (tenant_id, from_currency, to_currency, rate_date, rate, source) "
        "VALUES (%s, 'USD', 'NGN', '2026-01-10', 1540, 'manual')",
        [A],
    )
    assert one(c, "SELECT ledger.rate('USD', 'NGN', '2026-01-12')") == 1540
    err(c, "42501", lambda: c.execute("UPDATE ledger.fx_rates SET rate = 1 WHERE source = 'test'"))
    err(
        c,
        "42501",
        lambda: c.execute(
            "INSERT INTO ledger.fx_rates (tenant_id, from_currency, to_currency, rate_date, rate, source) "
            "VALUES (NULL, 'USD', 'NGN', '2026-01-11', 1, 'forged')"
        ),
    )
    err(
        c,
        "LG008",
        lambda: post(
            c,
            draft(
                c,
                EA,
                "2026-01-12",
                "Two rates",
                [
                    {"a": "1010", "dr": 100, "ccy": "USD", "rate": 1500},
                    {"a": "4000", "cr": 100, "ccy": "USD", "rate": 1400},
                ],
            ),
        ),
    )
    ids["conv"] = draft(
        c,
        EA,
        "2026-01-14",
        "Sell USD 50 for naira",
        [{"a": "1000", "dr": 77500, "ccy": "NGN"}, {"a": "1010", "cr": 50, "ccy": "USD", "rate": 1550}],
    )
    assert post(c, ids["conv"]) == "JE-00004"
    err(
        c,
        "LG008",
        lambda: post(
            c,
            draft(
                c,
                EA,
                "2026-01-14",
                "Bad conversion",
                [{"a": "1000", "dr": 77000, "ccy": "NGN"}, {"a": "1010", "cr": 50, "ccy": "USD", "rate": 1550}],
            ),
        ),
    )


# ============================================================ 7. reversal
def test_7_reversal(worker):
    c = worker()
    rev = "SELECT ledger.reverse_entry(%s, %s, %s)"
    err(c, "LG001", lambda: c.execute(rev, [ids["usd"], "2026-01-15", " "]))
    ids["usd_rev"] = one(c, rev, [ids["usd"], "2026-01-15", "Booked to the wrong family"])
    row = c.execute(
        "SELECT status, kind, number, reverses_entry_id FROM ledger.journal_entries WHERE id = %s", [ids["usd_rev"]]
    ).fetchone()
    assert row == ("posted", "reversal", "JE-00005", ids["usd"])
    row = c.execute(
        "SELECT reversed_by_entry_id, description FROM ledger.journal_entries WHERE id = %s", [ids["usd"]]
    ).fetchone()
    assert row == (ids["usd_rev"], "Fees from a diaspora parent in USD")
    assert (bal(c, EA, "4000"), bal(c, EA, "7950"), bal(c, EA, "1010")) == (0, 0, Decimal("-77500"))
    err(c, "LG001", lambda: c.execute(rev, [ids["usd"], "2026-01-16", "again"]))
    err(c, "LG001", lambda: c.execute(rev, [ids["d1"], "2026-01-16", "draft"]))


# ============================================================ 8. revaluation
def test_8_revaluation(worker):
    c = worker()
    ids["buy"] = draft(
        c,
        EA,
        "2026-01-20",
        "Buy USD 200",
        [{"a": "1010", "dr": 200, "ccy": "USD", "rate": 1540}, {"a": "1000", "cr": 308000, "ccy": "NGN"}],
    )
    assert post(c, ids["buy"]) == "JE-00006"
    # USD 150 at the closing rate 1,600 = ₦240,000; carrying is 308,000 − 77,500 = ₦230,500; gain ₦9,500.
    ids["reval"] = one(c, "SELECT ledger.revalue(%s, '2026-01-31')", [EA])
    row = c.execute(
        "SELECT status, kind, auto_reverse_on::text FROM ledger.journal_entries WHERE id = %s", [ids["reval"]]
    ).fetchone()
    assert row == ("posted", "revaluation", "2026-02-01")
    assert (bal(c, EA, "1010"), bal(c, EA, "7900")) == (Decimal("240000"), Decimal("-9500"))
    assert (
        one(
            c,
            "SELECT sum(debit - credit) FROM ledger.period_balances b JOIN ledger.accounts a ON a.id = b.account_id "
            "WHERE a.code = '1010' AND a.entity_id = %s AND b.currency_code = 'USD'",
            [EA],
        )
        == 150
    )
    assert one(c, "SELECT ledger.revalue(%s, '2026-01-31')", [EA]) is None
    assert one(c, "SELECT count(*) FROM ledger.journal_entries WHERE kind = 'revaluation' AND status = 'posted'") == 1
    ids["reval_rev"] = one(
        c,
        "SELECT ledger.reverse_entry(%s, '2026-02-01', 'Automatic reversal of revaluation', 'Automatic reversal')",
        [ids["reval"]],
    )
    assert (bal(c, EA, "1010"), bal(c, EA, "7900")) == (Decimal("230500"), 0)


# ============================================================ 9. year end
def test_9_year_end(worker):
    c = worker()
    ids["sale"] = draft(
        c, EA, "2026-12-15", "Tuition received", [{"a": "1000", "dr": 500000}, {"a": "4000", "cr": 500000}]
    )
    assert post(c, ids["sale"]) is not None
    # Close: income 500,000 − rent 120,000 = surplus 380,000 to retained earnings, in the closing period.
    ids["close"] = draft(
        c,
        EA,
        "2026-12-31",
        "Close FY2026 to retained earnings",
        [{"a": "4000", "dr": 500000}, {"a": "6000", "cr": 120000}, {"a": "3900", "cr": 380000}],
        "closing",
    )
    assert post(c, ids["close"]) is not None
    assert (
        one(
            c,
            "SELECT p.kind FROM ledger.journal_entries e JOIN ledger.periods p ON p.id = e.period_id WHERE e.id = %s",
            [ids["close"]],
        )
        == "closing"
    )
    tb = "SELECT {} FROM ledger.trial_balance(%s, '2026-01-01', '2026-12-31'{}) WHERE code = %s"
    assert one(c, tb.format("credit - debit", ""), [EA, "4000"]) == 500000
    assert one(c, tb.format("closing", ", true"), [EA, "4000"]) == 0
    assert one(c, tb.format("closing", ", true"), [EA, "3900"]) == -380000


# ============================================================ 10. whole-ledger invariants
def test_10_invariants(worker):
    c = worker()
    assert one(c, "SELECT count(*) FROM ledger.check_balances(%s)", [EA]) == 0
    assert one(
        c,
        "SELECT sum(closing) = 0 AND sum(debit) = sum(credit) "
        "FROM ledger.trial_balance(%s, '2026-01-01', '2026-12-31', true)",
        [EA],
    )
    n, mx, mn = c.execute(
        "SELECT count(*), max(substr(number, 4)::int), min(substr(number, 4)::int) "
        "FROM ledger.journal_entries WHERE status = 'posted' AND entity_id = %s",
        [EA],
    ).fetchone()
    assert n == mx and mn == 1  # 1..N with no gaps, despite every refused attempt in between
    assert (
        one(
            c,
            "SELECT count(*) FROM ledger.general_ledger g JOIN ledger.journal_entries e ON e.id = g.entry_id "
            "WHERE e.status <> 'posted'",
        )
        == 0
    )
    assert one(
        c,
        "SELECT sum(base_debit - base_credit) FROM ledger.general_ledger g JOIN ledger.accounts a "
        "ON a.id = g.account_id WHERE a.code = '1000' AND a.entity_id = %s",
        [EA],
    ) == bal(c, EA, "1000")
    c.execute("UPDATE ledger.journal_entries SET status = 'void' WHERE id = %s", [ids["d1"]])
    err(c, "LG001", lambda: post(c, ids["d1"]))


# ============================================================ 11. tenant isolation
def test_11_tenant_isolation(worker, connect):
    c = worker(B)
    for table in ("journal_entries", "journal_lines", "period_balances", "general_ledger"):
        assert one(c, f"SELECT count(*) FROM ledger.{table}") == 0, table
    assert one(c, "SELECT count(*) FROM ledger.accounts") == 2
    assert one(c, "SELECT count(*) FROM ledger.trial_balance(%s, '2026-01-01', '2026-12-31')", [EA]) == 0
    assert one(c, "SELECT count(*) FROM ledger.check_balances(%s)", [EA]) == 0
    err(c, "LT003", lambda: post(c, ids["d1"]))
    err(c, "LT003", lambda: c.execute("SELECT ledger.reverse_entry(%s, '2026-01-20', 'attack')", [ids["capital"]]))
    err(c, "LT003", lambda: c.execute("SELECT ledger.revalue(%s, '2026-01-31')", [EA]))
    assert one(c, "SELECT ledger.rate('USD', 'NGN', '2026-01-12')") == Decimal("1537.455")  # A's private rate unseen
    err(
        c,
        "42501",
        lambda: c.execute(
            "INSERT INTO ledger.journal_entries (tenant_id, entity_id, entry_date, description, base_currency) "
            "VALUES (%s, %s, '2026-01-09', 'Planted', 'NGN')",
            [A, EA],
        ),
    )
    err(
        c,
        "42501",
        lambda: c.execute(
            "INSERT INTO ledger.accounts (tenant_id, entity_id, code, name, type, subtype) "
            "VALUES (%s, %s, '9999', 'Planted', 'asset', 'bank')",
            [A, EA],
        ),
    )
    c.execute("UPDATE ledger.periods SET lock_state = 'soft_locked' WHERE entity_id = %s", [EA])
    c.execute("UPDATE ledger.accounts SET name = 'Hijacked' WHERE entity_id = %s", [EA])
    assert (
        post(c, draft(c, EB, "2026-01-05", "Capital", [{"a": "1000", "dr": 250000}, {"a": "3000", "cr": 250000}]))
        == "JE-00001"
    )  # each school has its own sequence
    c.commit()

    nobody = connect("edu_worker")
    err(nobody, "LT001", lambda: nobody.execute("SELECT count(*) FROM ledger.journal_entries"))
    err(nobody, "LT001", lambda: post(nobody, ids["d1"]))
    nobody.rollback()

    a = worker(A)
    assert one(a, "SELECT count(*) FROM ledger.check_balances(%s)", [EA]) == 0
    assert bal(a, EA, "1000") == 1000000 - 120000 + 77500 - 308000 + 500000
    assert (
        one(a, "SELECT lock_state FROM ledger.periods WHERE name = '2026-03' AND entity_id = %s", [EA]) == "hard_locked"
    )
    assert one(a, "SELECT lock_state FROM ledger.periods WHERE name = '2026-01' AND entity_id = %s", [EA]) == "open"
    assert one(a, "SELECT count(*) FROM ledger.accounts WHERE name = 'Hijacked'") == 0
