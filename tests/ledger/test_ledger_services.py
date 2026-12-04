"""Django ledger services: books from the school template, posting, refusals, locks, year end, audit."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.audit.services import verify_chain
from apps.core.db import system_session, tenant_session
from apps.finance_ledger import services as ledger
from apps.finance_ledger.services import LedgerError, Line, load_template

FY = ("2026/2027", date(2026, 9, 1), date(2027, 8, 31))  # a September–August school year


@pytest.fixture
def school(world):
    w = world()
    with tenant_session(w.token, w.tenant_id):
        w.entity = ledger.setup_books(
            legal_name="Greenfield Mixed Boarding College Ltd",
            fiscal_year=FY,
            school_id=w.school["id"],
            allow_draft_template=True,
        )
    return w


def periods(entity):
    return ledger._run(
        "SELECT name, kind, lock_state, id FROM ledger.periods WHERE entity_id = %s ORDER BY period_no",
        [entity],
        fetch="all",
    )


def test_template_is_well_formed():
    tpl = load_template("NG-SCHOOL.2026.1")
    codes = [a["code"] for a in tpl["accounts"]]
    assert len(codes) == len(set(codes))
    roles = [a["role_key"] for a in tpl["accounts"] if "role_key" in a]
    assert len(roles) == len(set(roles))
    systems = {a["system_role"] for a in tpl["accounts"] if "system_role" in a}
    assert systems == {
        "retained_earnings",
        "opening_balance_equity",
        "fx_unrealised",
        "fx_realised",
        "rounding",
        "suspense",
    }
    for needed in (
        "fees_receivable",
        "fees_in_advance",
        "wallet_liability",
        "payment_clearing",
        "tuition_income",
        "paye_payable",
        "pension_payable",
        "net_pay_clearing",
        "ap_trade",
        "exam_fees_payable",
    ):
        assert needed in roles, needed
    assert tpl["review"]["status"] == "draft"


def test_draft_template_is_refused_for_real_books(world):
    w = world()
    with tenant_session(w.token, w.tenant_id), pytest.raises(LedgerError) as exc:
        ledger.setup_books(legal_name="Real School Ltd", fiscal_year=FY)
    assert exc.value.code == "LG003"


def test_setup_books_creates_chart_calendar_and_series(school):
    with tenant_session(school.token, school.tenant_id):
        p = periods(school.entity)
        assert len(p) == 13 and p[0][0] == "2026-09" and p[11][0] == "2027-08" and p[12][1] == "closing"
        (n_accounts,) = ledger._run("SELECT count(*) FROM ledger.accounts WHERE entity_id = %s", [school.entity])
        assert n_accounts == len(load_template("NG-SCHOOL.2026.1")["accounts"])
        assert verify_chain()["ok"]


def test_post_through_role_keys_with_gap_free_numbers(school):
    with tenant_session(school.token, school.tenant_id):
        _, n1 = ledger.record_journal(
            school.entity,
            date(2026, 9, 8),
            "Cash tuition at the bursary",
            [Line("cash_on_hand", debit="250000"), Line("tuition_income", credit="250000")],
        )
        with pytest.raises(LedgerError):
            ledger.record_journal(
                school.entity,
                date(2026, 9, 8),
                "Unbalanced",
                [Line("cash_on_hand", debit="100"), Line("tuition_income", credit="99")],
            )
        _, n2 = ledger.record_journal(
            school.entity, date(2026, 9, 9), "Diesel", [Line("6210", debit="80000"), Line("bank_main", credit="80000")]
        )
        assert (n1, n2) == ("JV-000001", "JV-000002")
        assert ledger.account_balance(school.entity, "cash_on_hand") == Decimal("250000")
        assert ledger.check_balances(school.entity) == []


def test_floats_are_refused_before_reaching_the_database():
    with pytest.raises(TypeError):
        Line("cash_on_hand", debit=0.1)


def test_fees_receivable_is_a_control_account(school):
    with tenant_session(school.token, school.tenant_id):
        with pytest.raises(LedgerError) as exc:
            ledger.record_journal(
                school.entity,
                date(2026, 9, 10),
                "Manual fees",
                [Line("fees_receivable", debit="1000"), Line("tuition_income", credit="1000")],
            )
        assert exc.value.code == "LG007"
        # From a sub-ledger document (Phase 2 Step 2: fee invoices) it posts.
        _, number = ledger.record_journal(
            school.entity,
            date(2026, 9, 10),
            "Term 1 invoice INV-0001",
            [Line("fees_receivable", debit="1000"), Line("tuition_income", credit="1000")],
            kind="document",
            source=("fees.invoice", school.school["id"]),
        )
        assert number.startswith("JV-")


def test_reverse_service(school):
    with tenant_session(school.token, school.tenant_id):
        entry, _ = ledger.record_journal(
            school.entity,
            date(2026, 9, 11),
            "Wrong account",
            [Line("6230", debit="5000"), Line("bank_main", credit="5000")],
        )
        ledger.reverse(entry, date(2026, 9, 12), "Posted to repairs instead of cleaning")
        assert ledger.account_balance(school.entity, "6230") == 0


def test_period_locks(school):
    with tenant_session(school.token, school.tenant_id):
        sept = periods(school.entity)[0][3]
        ledger.set_period_lock(sept, "soft_locked", reason="September reported to the board")
        lines = [Line("6210", debit="1000"), Line("bank_main", credit="1000")]
        with pytest.raises(LedgerError) as exc:
            ledger.record_journal(school.entity, date(2026, 9, 20), "Late diesel invoice", lines)
        assert exc.value.code == "LG006"
        _, number = ledger.record_journal(
            school.entity,
            date(2026, 9, 20),
            "Late diesel invoice",
            lines,
            lock_override_reason="Supplier invoice arrived after reporting",
        )
        assert number
        ledger.set_period_lock(sept, "hard_locked", reason="Board signed off September")
        with pytest.raises(LedgerError) as exc:
            ledger.set_period_lock(sept, "open", reason="try to reopen fully")
        assert exc.value.code == "LG006"
        ledger.set_period_lock(sept, "soft_locked", reason="Audit adjustment needed")
        with pytest.raises(LedgerError):
            ledger.set_period_lock(sept, "open", reason="")


def test_year_end_close(school):
    with tenant_session(school.token, school.tenant_id):
        ledger.record_journal(
            school.entity,
            date(2026, 10, 1),
            "Tuition received",
            [Line("bank_main", debit="9000000"), Line("tuition_income", credit="9000000")],
        )
        ledger.record_journal(
            school.entity,
            date(2026, 10, 2),
            "Boarding fees received",
            [Line("bank_main", debit="3000000"), Line("boarding_income", credit="3000000")],
        )
        ledger.record_journal(
            school.entity,
            date(2026, 10, 28),
            "October salaries",
            [Line("salaries_teaching", debit="4500000"), Line("bank_main", credit="4500000")],
        )
        (fy_id,) = ledger._run("SELECT id FROM ledger.fiscal_years WHERE entity_id = %s", [school.entity])
        _, number = ledger.close_year(school.entity, fy_id)
        tb_closed = {r["code"]: r for r in ledger.trial_balance(school.entity, FY[1], FY[2], include_closing=True)}
        tb_mgmt = {r["code"]: r for r in ledger.trial_balance(school.entity, FY[1], FY[2])}
        assert tb_closed["4000"]["closing"] == 0 and tb_closed["6000"]["closing"] == 0
        assert tb_closed["3900"]["closing"] == Decimal("-7500000")  # surplus to the accumulated fund
        assert tb_mgmt["4000"]["closing"] == Decimal("-9000000")  # management view keeps the year's income
        assert ledger.check_balances(school.entity) == []
        with pytest.raises(LedgerError):
            ledger.close_year(school.entity, fy_id)
        assert verify_chain()["ok"]


def test_background_job_posts_under_system_context(school):
    with system_session(school.tenant_id, "nightly gateway charges"):
        _, number = ledger.record_journal(
            school.entity,
            date(2026, 9, 30),
            "Paystack fees for September",
            [Line("bank_charges", debit="15250.75"), Line("bank_main", credit="15250.75")],
        )
        assert number.startswith("JV-")


def test_other_school_cannot_post_into_these_books(school, world):
    other = world()
    with tenant_session(other.token, other.tenant_id), pytest.raises(LedgerError) as exc:
        ledger.draft_entry(
            school.entity,
            date(2026, 9, 8),
            "Planted",
            [Line("cash_on_hand", debit="1"), Line("tuition_income", credit="1")],
        )
    assert exc.value.code == "LG007"  # the entity and its accounts don't exist from the other school's side
