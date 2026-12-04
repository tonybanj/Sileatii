-- =====================================================================
-- 0006 — Core ledger (ADR-0007). Ported from AccrualPlus
-- docs/architecture/phase-1/schema/ledger.sql (verified there on PG16 by 93
-- assertions; re-verified here by tests/ledger/test_ledger_scenarios.py).
--
-- The rules this file makes impossible to break, whoever is connected:
--   1. A posted journal balances in base currency (and in its transaction
--      currency when it has only one).
--   2. A posted journal never changes. Corrections are new, reversing entries.
--   3. Nothing posts into a locked period, an archived or non-posting
--      account, or another school's account.
--   4. Period balances always equal the sum of posted lines (same transaction).
--   5. Money is NUMERIC, rounded to the currency's minor units at posting.
--
-- edu_ledger_writer (NOLOGIN) owns the posting functions and is the only role
-- that can mark an entry posted or write period balances. Service roles can
-- prepare drafts and call the functions; they cannot reach the ledger any
-- other way, even with SQL injection.
--
-- Changes from AccrualPlus: role/schema names; ledger.entities (linked to a
-- school) instead of core.entities; journal numbers from core.numbering_series
-- key 'ledger.journal:<entity>'; no firm snapshots; a hard-locked period can
-- only be reopened to soft-locked (02-periods-and-close §3, now enforced).
-- Error codes: LG001 posting path · LG002 immutable · LG003 account rule ·
-- LG004 base currency · LG005 no period · LG006 locked · LG007 invalid line ·
-- LG008 does not balance · LG010 no exchange rate.
-- =====================================================================
SET LOCAL ROLE edu_owner;

-- ---------------------------------------------------------------- shared domains & helpers
CREATE DOMAIN core.currency_code AS char(3) CHECK (VALUE ~ '^[A-Z]{3}$');
CREATE DOMAIN core.money_amount  AS numeric(20,6);
CREATE DOMAIN core.fx_rate       AS numeric(28,12) CHECK (VALUE > 0);

CREATE FUNCTION core.tg_touch() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  NEW.updated_at := now();
  NEW.version := OLD.version + 1;
  RETURN NEW;
END $$;

CREATE FUNCTION core.tg_forbid_delete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  RAISE EXCEPTION '% rows are never deleted', TG_TABLE_NAME USING ERRCODE = '42501';
END $$;

CREATE SCHEMA ledger;
GRANT USAGE ON SCHEMA ledger TO edu_runtime, edu_ledger_writer;
GRANT CREATE ON SCHEMA ledger TO edu_ledger_writer;

-- ---------------------------------------------------------------- reference
CREATE TABLE ledger.currencies (
  code        core.currency_code PRIMARY KEY,
  name        text NOT NULL,
  minor_units smallint NOT NULL CHECK (minor_units BETWEEN 0 AND 4)
);
INSERT INTO ledger.currencies VALUES
  ('NGN','Nigerian naira',2), ('USD','US dollar',2), ('GBP','Pound sterling',2), ('EUR','Euro',2),
  ('GHS','Ghanaian cedi',2), ('KES','Kenyan shilling',2), ('ZAR','South African rand',2),
  ('XOF','West African CFA franc',0), ('JPY','Japanese yen',0), ('KWD','Kuwaiti dinar',3);

-- ---------------------------------------------------------------- accounting entities
-- One set of books. Usually one per school; a group may keep several.
CREATE TABLE ledger.entities (
  id             uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id      uuid NOT NULL REFERENCES core.tenants(id),
  school_id      uuid,
  code           text NOT NULL CHECK (code ~ '^[A-Z0-9][A-Z0-9_-]{0,15}$'),
  legal_name     text NOT NULL,
  country        char(2) NOT NULL DEFAULT 'NG',
  base_currency  core.currency_code NOT NULL REFERENCES ledger.currencies(code),
  framework      text NOT NULL DEFAULT 'IFRS_SME' CHECK (framework IN ('IFRS','IFRS_SME','US_GAAP')),
  coa_template   text,
  status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, code),
  FOREIGN KEY (tenant_id, school_id) REFERENCES core.schools(tenant_id, id)
);

-- Exchange rates: 1 unit of from_currency = rate units of to_currency.
-- tenant_id NULL = provider rate shared by everyone; a tenant row overrides it.
CREATE TABLE ledger.fx_rates (
  id            uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id     uuid REFERENCES core.tenants(id),
  from_currency core.currency_code NOT NULL REFERENCES ledger.currencies(code),
  to_currency   core.currency_code NOT NULL REFERENCES ledger.currencies(code),
  rate_date     date NOT NULL,
  rate_type     text NOT NULL DEFAULT 'spot' CHECK (rate_type IN ('spot','closing','average')),
  rate          core.fx_rate NOT NULL,
  source        text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  created_by    uuid DEFAULT ctx.current_user_id(),
  CHECK (from_currency <> to_currency)
);
CREATE UNIQUE INDEX fx_rates_uq ON ledger.fx_rates (tenant_id, from_currency, to_currency, rate_date, rate_type) NULLS NOT DISTINCT;

-- ---------------------------------------------------------------- chart of accounts
CREATE TABLE ledger.accounts (
  id             uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id      uuid NOT NULL,
  entity_id      uuid NOT NULL,
  code           text NOT NULL CHECK (code ~ '^[A-Za-z0-9][A-Za-z0-9.\-]{0,19}$'),
  name           text NOT NULL,
  type           text NOT NULL CHECK (type IN ('asset','liability','equity','income','expense')),
  subtype        text NOT NULL,
  parent_id      uuid,
  is_postable    boolean NOT NULL DEFAULT true,
  currency_code  core.currency_code REFERENCES ledger.currencies(code),
  is_monetary    boolean NOT NULL DEFAULT false,
  is_control     boolean NOT NULL DEFAULT false,
  system_role    text CHECK (system_role IN ('retained_earnings','opening_balance_equity','fx_unrealised',
                                              'fx_realised','rounding','suspense')),
  -- Account role keys let sub-ledgers and integrations (fees, payroll from AdhereHR)
  -- post by meaning ('fees_receivable', 'paye_payable') instead of by code.
  role_key       text CHECK (role_key ~ '^[a-z][a-z0-9_]{1,40}$'),
  cash_flow_tag  text CHECK (cash_flow_tag IN ('operating','investing','financing','cash')),
  status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at timestamptz NOT NULL DEFAULT now(), created_by uuid DEFAULT ctx.current_user_id(),
  updated_at timestamptz NOT NULL DEFAULT now(), updated_by uuid,
  version    integer NOT NULL DEFAULT 1,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, entity_id, id),
  UNIQUE (tenant_id, entity_id, code),
  FOREIGN KEY (tenant_id, entity_id) REFERENCES ledger.entities(tenant_id, id),
  FOREIGN KEY (tenant_id, entity_id, parent_id) REFERENCES ledger.accounts(tenant_id, entity_id, id),
  CHECK (system_role IS NULL OR status = 'active')
);
CREATE UNIQUE INDEX accounts_system_role_uq ON ledger.accounts (tenant_id, entity_id, system_role) WHERE system_role IS NOT NULL;
CREATE UNIQUE INDEX accounts_role_key_uq ON ledger.accounts (tenant_id, entity_id, role_key) WHERE role_key IS NOT NULL;

-- ---------------------------------------------------------------- calendar
CREATE TABLE ledger.fiscal_years (
  id          uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id   uuid NOT NULL,
  entity_id   uuid NOT NULL,
  name        text NOT NULL,
  start_date  date NOT NULL,
  end_date    date NOT NULL,
  status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
  closed_at   timestamptz, closed_by uuid,
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, entity_id, id),
  UNIQUE (tenant_id, entity_id, name),
  FOREIGN KEY (tenant_id, entity_id) REFERENCES ledger.entities(tenant_id, id),
  CHECK (end_date > start_date),
  EXCLUDE USING gist (entity_id WITH =, daterange(start_date, end_date, '[]') WITH &&)
);

CREATE TABLE ledger.periods (
  id             uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id      uuid NOT NULL,
  entity_id      uuid NOT NULL,
  fiscal_year_id uuid NOT NULL,
  period_no      smallint NOT NULL CHECK (period_no BETWEEN 1 AND 99),
  name           text NOT NULL,
  -- 'closing' periods share the year's last day and hold only year-end entries,
  -- so ordinary periods' profit and loss is never disturbed by the close.
  kind           text NOT NULL DEFAULT 'normal' CHECK (kind IN ('normal','closing')),
  start_date     date NOT NULL,
  end_date       date NOT NULL,
  -- open · soft_locked (posting needs a written reason) · hard_locked (nobody)
  lock_state     text NOT NULL DEFAULT 'open' CHECK (lock_state IN ('open','soft_locked','hard_locked')),
  locked_at      timestamptz, locked_by uuid,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(), updated_by uuid,
  version        integer NOT NULL DEFAULT 1,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, entity_id, id),
  UNIQUE (tenant_id, fiscal_year_id, period_no),
  FOREIGN KEY (tenant_id, entity_id, fiscal_year_id) REFERENCES ledger.fiscal_years(tenant_id, entity_id, id),
  CHECK (end_date >= start_date),
  EXCLUDE USING gist (entity_id WITH =, daterange(start_date, end_date, '[]') WITH &&) WHERE (kind = 'normal')
);

-- ---------------------------------------------------------------- dimensions
CREATE TABLE ledger.dimensions (
  id         uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id  uuid NOT NULL REFERENCES core.tenants(id),
  key        text NOT NULL CHECK (key ~ '^[a-z][a-z0-9_]{0,30}$'),
  name       text NOT NULL,
  status     text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, key)
);
CREATE TABLE ledger.dimension_values (
  id           uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id    uuid NOT NULL,
  dimension_id uuid NOT NULL,
  code         text NOT NULL,
  name         text NOT NULL,
  status       text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, dimension_id, code),
  FOREIGN KEY (tenant_id, dimension_id) REFERENCES ledger.dimensions(tenant_id, id)
);

-- ---------------------------------------------------------------- journals
CREATE TABLE ledger.journal_entries (
  id                   uuid PRIMARY KEY DEFAULT ctx.uuid_v7(),
  tenant_id            uuid NOT NULL,
  entity_id            uuid NOT NULL,
  number               text,           -- allocated at posting: drafts never consume numbers
  entry_date           date NOT NULL,
  period_id            uuid,           -- resolved at posting
  kind                 text NOT NULL DEFAULT 'manual'
                       CHECK (kind IN ('manual','opening','adjusting','reversal','revaluation','closing','document')),
  description          text NOT NULL CHECK (length(trim(description)) > 0),
  source_type          text, source_id uuid, posting_rule_version text,
  status               text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','posted','void')),
  reverses_entry_id    uuid,
  reversed_by_entry_id uuid,
  auto_reverse_on      date,
  idempotency_key      text,
  lock_override_reason text,
  base_currency        core.currency_code NOT NULL,
  total_base           core.money_amount,
  posted_at            timestamptz, posted_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(), created_by uuid DEFAULT ctx.current_user_id(),
  updated_at timestamptz NOT NULL DEFAULT now(), updated_by uuid,
  version    integer NOT NULL DEFAULT 1,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, entity_id, id),
  UNIQUE (tenant_id, entity_id, number),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, entity_id) REFERENCES ledger.entities(tenant_id, id),
  FOREIGN KEY (tenant_id, entity_id, period_id) REFERENCES ledger.periods(tenant_id, entity_id, id),
  FOREIGN KEY (tenant_id, entity_id, reverses_entry_id)    REFERENCES ledger.journal_entries(tenant_id, entity_id, id),
  FOREIGN KEY (tenant_id, entity_id, reversed_by_entry_id) REFERENCES ledger.journal_entries(tenant_id, entity_id, id),
  CHECK ((status = 'posted') = (number IS NOT NULL AND period_id IS NOT NULL AND posted_at IS NOT NULL)),
  CHECK ((source_type IS NULL) = (source_id IS NULL)),
  CHECK ((kind = 'reversal') = (reverses_entry_id IS NOT NULL))
);
CREATE UNIQUE INDEX journal_entries_source_uq ON ledger.journal_entries (tenant_id, source_type, source_id, kind)
  WHERE source_type IS NOT NULL AND status = 'posted' AND reversed_by_entry_id IS NULL AND kind <> 'reversal';
CREATE INDEX journal_entries_date_idx ON ledger.journal_entries (tenant_id, entity_id, entry_date) WHERE status = 'posted';

CREATE TABLE ledger.journal_lines (
  tenant_id     uuid NOT NULL,
  entity_id     uuid NOT NULL,
  entry_id      uuid NOT NULL,
  line_no       integer NOT NULL CHECK (line_no >= 1),
  account_id    uuid NOT NULL,
  description   text,
  currency_code core.currency_code NOT NULL REFERENCES ledger.currencies(code),
  debit         core.money_amount NOT NULL DEFAULT 0 CHECK (debit >= 0),
  credit        core.money_amount NOT NULL DEFAULT 0 CHECK (credit >= 0),
  fx_rate       core.fx_rate,          -- base units per line-currency unit; NULL = look up at posting
  base_debit    core.money_amount NOT NULL DEFAULT 0 CHECK (base_debit >= 0),
  base_credit   core.money_amount NOT NULL DEFAULT 0 CHECK (base_credit >= 0),
  entry_date    date,
  dimensions    jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(dimensions) = 'object'),
  PRIMARY KEY (tenant_id, entry_id, line_no),
  FOREIGN KEY (tenant_id, entity_id, entry_id)   REFERENCES ledger.journal_entries(tenant_id, entity_id, id),
  FOREIGN KEY (tenant_id, entity_id, account_id) REFERENCES ledger.accounts(tenant_id, entity_id, id),
  CHECK (debit = 0 OR credit = 0),
  CHECK (base_debit = 0 OR base_credit = 0)
);
CREATE INDEX journal_lines_account_idx ON ledger.journal_lines (tenant_id, account_id, entry_date);
CREATE INDEX journal_lines_dims_idx ON ledger.journal_lines USING gin (dimensions jsonb_path_ops);

-- Running totals per account, period and currency, kept by post_entry in the
-- same transaction as the journal (ADR-0010).
CREATE TABLE ledger.period_balances (
  tenant_id     uuid NOT NULL,
  entity_id     uuid NOT NULL,
  account_id    uuid NOT NULL,
  period_id     uuid NOT NULL,
  currency_code core.currency_code NOT NULL,
  debit         core.money_amount NOT NULL DEFAULT 0,
  credit        core.money_amount NOT NULL DEFAULT 0,
  base_debit    core.money_amount NOT NULL DEFAULT 0,
  base_credit   core.money_amount NOT NULL DEFAULT 0,
  entries_count integer NOT NULL DEFAULT 0,
  updated_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, account_id, period_id, currency_code),
  FOREIGN KEY (tenant_id, entity_id, account_id) REFERENCES ledger.accounts(tenant_id, entity_id, id),
  FOREIGN KEY (tenant_id, entity_id, period_id)  REFERENCES ledger.periods(tenant_id, entity_id, id)
);

-- ---------------------------------------------------------------- RLS + grants
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['ledger.entities','ledger.accounts','ledger.fiscal_years','ledger.periods','ledger.dimensions',
                           'ledger.dimension_values','ledger.journal_entries','ledger.journal_lines','ledger.period_balances']
  LOOP
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', t);
    EXECUTE format($p$CREATE POLICY tenant_isolation ON %s TO edu_runtime
                        USING      (tenant_id = (SELECT ctx.require_tenant_id()))
                        WITH CHECK (tenant_id = (SELECT ctx.require_tenant_id()))$p$, t);
    EXECUTE format($p$CREATE POLICY writer_tenant ON %s TO edu_ledger_writer
                        USING      (tenant_id = (SELECT ctx.require_tenant_id()))
                        WITH CHECK (tenant_id = (SELECT ctx.require_tenant_id()))$p$, t);
    EXECUTE format('GRANT SELECT ON %s TO edu_runtime, edu_ledger_writer', t);
  END LOOP;
END $$;
-- Service roles: set up the books and prepare drafts.
GRANT INSERT, UPDATE ON ledger.entities, ledger.accounts, ledger.fiscal_years, ledger.periods, ledger.dimensions,
                        ledger.dimension_values, ledger.journal_entries, ledger.journal_lines TO edu_runtime;
-- The posting role: finish entries and keep the balances. Nothing else.
GRANT INSERT, UPDATE ON ledger.journal_entries, ledger.journal_lines, ledger.period_balances TO edu_ledger_writer;
GRANT UPDATE (updated_at, version) ON ledger.periods TO edu_ledger_writer;   -- lets posting share-lock the period
GRANT SELECT, UPDATE (next_value) ON core.numbering_series TO edu_ledger_writer;
CREATE POLICY writer_tenant ON core.numbering_series TO edu_ledger_writer
  USING (tenant_id = (SELECT ctx.require_tenant_id())) WITH CHECK (tenant_id = (SELECT ctx.require_tenant_id()));
-- Draft lines may be replaced; a trigger refuses it once the entry is posted.
GRANT DELETE ON ledger.journal_lines TO edu_runtime;

-- Reference data: readable by everyone who can use the ledger, written only by migrations.
ALTER TABLE ledger.currencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE ledger.currencies FORCE ROW LEVEL SECURITY;
CREATE POLICY reference_read ON ledger.currencies FOR SELECT TO edu_runtime, edu_ledger_writer USING (true);
GRANT SELECT ON ledger.currencies TO edu_runtime, edu_ledger_writer;
ALTER TABLE ledger.fx_rates ENABLE ROW LEVEL SECURITY;
ALTER TABLE ledger.fx_rates FORCE ROW LEVEL SECURITY;
CREATE POLICY rate_read ON ledger.fx_rates FOR SELECT TO edu_runtime, edu_ledger_writer
  USING (tenant_id IS NULL OR tenant_id = (SELECT ctx.current_tenant_id()));
CREATE POLICY rate_write ON ledger.fx_rates FOR INSERT TO edu_runtime
  WITH CHECK (tenant_id = (SELECT ctx.require_tenant_id()));
CREATE POLICY seed_global ON ledger.fx_rates TO edu_owner USING (tenant_id IS NULL) WITH CHECK (tenant_id IS NULL);
GRANT SELECT, INSERT ON ledger.fx_rates TO edu_runtime;    -- rates are never edited: a correction is a new dated row
GRANT SELECT ON ledger.fx_rates TO edu_ledger_writer;

-- ================================================================ guards
-- Posted entries are frozen. The only thing that may change afterwards is the
-- pointer to the entry that reversed them, set once by the writer.
CREATE FUNCTION ledger.tg_entry_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'draft' OR NEW.number IS NOT NULL OR NEW.posted_at IS NOT NULL THEN
      RAISE EXCEPTION 'journal entries start as drafts; post them with ledger.post_entry' USING ERRCODE = 'LG001';
    END IF;
    IF NEW.kind IN ('reversal','revaluation') AND current_user <> 'edu_ledger_writer' THEN
      RAISE EXCEPTION '% entries are created by the ledger, not by hand', NEW.kind USING ERRCODE = 'LG001';
    END IF;
    RETURN NEW;
  END IF;
  IF OLD.status = 'posted' THEN
    IF current_user <> 'edu_ledger_writer'
       OR NEW.reversed_by_entry_id IS NOT DISTINCT FROM OLD.reversed_by_entry_id
       OR OLD.reversed_by_entry_id IS NOT NULL
       OR (to_jsonb(NEW) - 'reversed_by_entry_id' - 'updated_at' - 'updated_by' - 'version')
          IS DISTINCT FROM (to_jsonb(OLD) - 'reversed_by_entry_id' - 'updated_at' - 'updated_by' - 'version') THEN
      RAISE EXCEPTION 'posted journal entries are immutable; reverse the entry instead' USING ERRCODE = 'LG002';
    END IF;
  ELSIF OLD.status = 'void' THEN
    RAISE EXCEPTION 'void drafts cannot be changed' USING ERRCODE = 'LG002';
  ELSIF NEW.status = 'posted' AND current_user <> 'edu_ledger_writer' THEN
    RAISE EXCEPTION 'post journal entries with ledger.post_entry' USING ERRCODE = 'LG001';
  ELSIF NEW.kind IS DISTINCT FROM OLD.kind AND NEW.kind IN ('reversal','revaluation') THEN
    RAISE EXCEPTION 'a draft cannot become a % entry', NEW.kind USING ERRCODE = 'LG001';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER entry_guard BEFORE INSERT OR UPDATE ON ledger.journal_entries
  FOR EACH ROW EXECUTE FUNCTION ledger.tg_entry_guard();
CREATE TRIGGER no_delete BEFORE DELETE ON ledger.journal_entries FOR EACH ROW EXECUTE FUNCTION core.tg_forbid_delete();
CREATE TRIGGER touch     BEFORE UPDATE ON ledger.journal_entries FOR EACH ROW EXECUTE FUNCTION core.tg_touch();

CREATE FUNCTION ledger.tg_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE v_entry uuid := CASE WHEN TG_OP = 'DELETE' THEN OLD.entry_id ELSE NEW.entry_id END; v_status text;
BEGIN
  SELECT status INTO v_status FROM ledger.journal_entries WHERE id = v_entry;
  IF v_status IS DISTINCT FROM 'draft' THEN
    RAISE EXCEPTION 'lines of a % journal entry cannot be changed', coalesce(v_status, 'missing') USING ERRCODE = 'LG002';
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;
CREATE TRIGGER line_guard BEFORE INSERT OR UPDATE OR DELETE ON ledger.journal_lines
  FOR EACH ROW EXECUTE FUNCTION ledger.tg_line_guard();

CREATE FUNCTION ledger.tg_account_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE v_used boolean;
BEGIN
  IF OLD.system_role IS NOT NULL AND (NEW.system_role IS DISTINCT FROM OLD.system_role OR NEW.type <> OLD.type OR NEW.status <> 'active') THEN
    RAISE EXCEPTION 'system accounts cannot be retyped or archived' USING ERRCODE = 'LG003';
  END IF;
  IF (NEW.type, NEW.currency_code, NEW.entity_id) IS DISTINCT FROM (OLD.type, OLD.currency_code, OLD.entity_id)
     OR (OLD.is_postable AND NOT NEW.is_postable) THEN
    SELECT EXISTS (SELECT 1 FROM ledger.period_balances b WHERE b.account_id = OLD.id) INTO v_used;
    IF v_used THEN
      RAISE EXCEPTION 'an account with postings cannot change type, currency or become a heading' USING ERRCODE = 'LG003';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER account_guard BEFORE UPDATE ON ledger.accounts FOR EACH ROW EXECUTE FUNCTION ledger.tg_account_guard();
CREATE TRIGGER touch     BEFORE UPDATE ON ledger.accounts FOR EACH ROW EXECUTE FUNCTION core.tg_touch();
CREATE TRIGGER no_delete BEFORE DELETE ON ledger.accounts FOR EACH ROW EXECUTE FUNCTION core.tg_forbid_delete();

-- Hard lock is absolute: reopening moves a period to soft-locked, so everything
-- posted after the reopen carries a reason. There is no path from hard to open.
CREATE FUNCTION ledger.tg_period_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  IF OLD.lock_state = 'hard_locked' AND NEW.lock_state = 'open' THEN
    RAISE EXCEPTION 'a hard-locked period reopens to soft-locked, never straight to open' USING ERRCODE = 'LG006';
  END IF;
  IF (NEW.start_date, NEW.end_date, NEW.kind, NEW.entity_id) IS DISTINCT FROM (OLD.start_date, OLD.end_date, OLD.kind, OLD.entity_id)
     AND EXISTS (SELECT 1 FROM ledger.period_balances b WHERE b.period_id = OLD.id) THEN
    RAISE EXCEPTION 'a period with postings cannot change its dates or kind' USING ERRCODE = 'LG006';
  END IF;
  IF NEW.lock_state IS DISTINCT FROM OLD.lock_state THEN
    NEW.locked_at := now();
    NEW.locked_by := ctx.current_user_id();
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER period_guard BEFORE UPDATE ON ledger.periods FOR EACH ROW EXECUTE FUNCTION ledger.tg_period_guard();
CREATE TRIGGER touch        BEFORE UPDATE ON ledger.periods FOR EACH ROW EXECUTE FUNCTION core.tg_touch();
CREATE TRIGGER no_delete    BEFORE DELETE ON ledger.periods FOR EACH ROW EXECUTE FUNCTION core.tg_forbid_delete();
CREATE TRIGGER no_delete    BEFORE DELETE ON ledger.fiscal_years FOR EACH ROW EXECUTE FUNCTION core.tg_forbid_delete();

-- ================================================================ functions
-- Units of p_to per unit of p_from on p_date: the tenant's own rate first, then the
-- shared rate; the exact date, else the latest within p_max_age days; direct, else
-- inverse. No rate → error. The engine never guesses a rate (ADR-0011).
CREATE FUNCTION ledger.rate(p_from text, p_to text, p_date date, p_type text DEFAULT 'spot', p_max_age integer DEFAULT 7)
RETURNS numeric
LANGUAGE plpgsql STABLE SET search_path = pg_catalog AS $$
DECLARE v numeric;
BEGIN
  IF p_from = p_to THEN RETURN 1; END IF;
  SELECT CASE WHEN r.from_currency = p_from THEN r.rate ELSE round(1 / r.rate, 12) END INTO v
    FROM ledger.fx_rates r
   WHERE ((r.from_currency = p_from AND r.to_currency = p_to) OR (r.from_currency = p_to AND r.to_currency = p_from))
     AND r.rate_type = p_type AND r.rate_date BETWEEN p_date - p_max_age AND p_date
   ORDER BY r.rate_date DESC, (r.tenant_id IS NOT NULL) DESC, (r.from_currency = p_from) DESC
   LIMIT 1;
  IF v IS NULL THEN
    RAISE EXCEPTION 'no % exchange rate for %/% on or within % days before %', p_type, p_from, p_to, p_max_age, p_date
      USING ERRCODE = 'LG010';
  END IF;
  RETURN v;
END $$;

CREATE FUNCTION ledger.round_money(p_amount numeric, p_currency text) RETURNS numeric
LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  SELECT round(p_amount, (SELECT minor_units FROM ledger.currencies WHERE code = p_currency))   -- half away from zero
$$;

-- A fiscal year with monthly periods and a 13th closing period. Calendar is per entity
-- (a school may run September–August or January–December).
CREATE FUNCTION ledger.create_fiscal_year(p_entity uuid, p_name text, p_start date, p_end date) RETURNS uuid
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE v_fy uuid; v_tenant uuid := ctx.require_tenant_id(); v_from date := p_start; v_no int := 0; v_to date;
BEGIN
  INSERT INTO ledger.fiscal_years (tenant_id, entity_id, name, start_date, end_date)
  VALUES (v_tenant, p_entity, p_name, p_start, p_end) RETURNING id INTO v_fy;
  WHILE v_from <= p_end LOOP
    v_no := v_no + 1;
    v_to := least((date_trunc('month', v_from) + interval '1 month - 1 day')::date, p_end);
    INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, start_date, end_date)
    VALUES (v_tenant, p_entity, v_fy, v_no, to_char(v_from, 'YYYY-MM'), v_from, v_to);
    v_from := v_to + 1;
  END LOOP;
  INSERT INTO ledger.periods (tenant_id, entity_id, fiscal_year_id, period_no, name, kind, start_date, end_date)
  VALUES (v_tenant, p_entity, v_fy, v_no + 1, p_name || '-close', 'closing', p_end, p_end);
  RETURN v_fy;
END $$;

GRANT EXECUTE ON FUNCTION ledger.rate(text, text, date, text, integer), ledger.round_money(numeric, text)
  TO edu_runtime, edu_ledger_writer;
GRANT EXECUTE ON FUNCTION ledger.create_fiscal_year(uuid, text, date, date) TO edu_runtime;
GRANT EXECUTE ON FUNCTION core.tg_touch(), core.tg_forbid_delete() TO edu_ledger_writer, edu_runtime;
GRANT EXECUTE ON FUNCTION ledger.tg_entry_guard(), ledger.tg_line_guard(), ledger.tg_account_guard(),
  ledger.tg_period_guard() TO edu_ledger_writer, edu_runtime;

SET LOCAL ROLE edu_ledger_writer;

-- THE posting function. Everything that reaches the ledger goes through here.
-- SECURITY DEFINER as edu_ledger_writer; row-level security still confines it
-- to the caller's tenant.
CREATE FUNCTION ledger.post_entry(p_entry uuid, p_lock_override_reason text DEFAULT NULL) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE
  e        ledger.journal_entries;
  p        ledger.periods;
  l        record;
  v_base   text;
  v_n      integer;
  v_ccys   integer;
  v_dr     numeric; v_cr numeric; v_bdr numeric; v_bcr numeric;
  v_diff   numeric;
  v_tol    numeric;
  v_round  uuid;
  v_number text;
  v_bad    text;
BEGIN
  PERFORM ctx.require_tenant_id();   -- no context: LT001, before anything else
  SELECT * INTO e FROM ledger.journal_entries WHERE id = p_entry FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'journal entry not found' USING ERRCODE = 'LT003'; END IF;
  IF e.status <> 'draft' THEN RAISE EXCEPTION 'journal entry is already %', e.status USING ERRCODE = 'LG001'; END IF;

  SELECT base_currency INTO v_base FROM ledger.entities WHERE id = e.entity_id;
  IF v_base <> e.base_currency THEN RAISE EXCEPTION 'entry base currency differs from the entity''s' USING ERRCODE = 'LG004'; END IF;

  -- 1. period: the normal period containing the date, or the year's closing period for closing entries
  SELECT * INTO p FROM ledger.periods
   WHERE entity_id = e.entity_id AND e.entry_date BETWEEN start_date AND end_date
     AND kind = CASE WHEN e.kind = 'closing' THEN 'closing' ELSE 'normal' END
   FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no accounting period contains %', e.entry_date USING ERRCODE = 'LG005'; END IF;
  IF p.lock_state = 'hard_locked' THEN
    RAISE EXCEPTION 'period % is locked', p.name USING ERRCODE = 'LG006';
  ELSIF p.lock_state = 'soft_locked' AND coalesce(length(trim(p_lock_override_reason)), 0) = 0 THEN
    RAISE EXCEPTION 'period % is locked; posting needs an override with a reason', p.name USING ERRCODE = 'LG006';
  END IF;

  -- 2. accounts: active, postable, right currency, control accounts only from sub-ledgers
  SELECT string_agg(format('line %s: %s', x.line_no, x.problem), '; ') INTO v_bad FROM (
    SELECT jl.line_no,
           CASE WHEN a.status <> 'active' THEN 'account ' || a.code || ' is archived'
                WHEN NOT a.is_postable THEN 'account ' || a.code || ' is a heading'
                WHEN a.currency_code IS NOT NULL AND a.currency_code <> jl.currency_code
                  THEN 'account ' || a.code || ' only takes ' || a.currency_code
                WHEN a.is_control AND e.source_type IS NULL AND e.kind NOT IN ('opening','reversal','revaluation','closing')
                  THEN 'account ' || a.code || ' is a control account; post through its sub-ledger'
                WHEN jl.debit = 0 AND jl.credit = 0 AND (e.kind NOT IN ('revaluation','reversal') OR (jl.base_debit = 0 AND jl.base_credit = 0))
                  THEN 'no amount'
           END AS problem
      FROM ledger.journal_lines jl JOIN ledger.accounts a ON a.id = jl.account_id
     WHERE jl.entry_id = e.id) x WHERE x.problem IS NOT NULL;
  IF v_bad IS NOT NULL THEN RAISE EXCEPTION '%', v_bad USING ERRCODE = 'LG007'; END IF;

  -- 3. dimensions: every referenced value exists, is active and belongs to the named dimension
  SELECT string_agg(format('line %s: unknown %s', jl.line_no, d.key), '; ') INTO v_bad
    FROM ledger.journal_lines jl, jsonb_each_text(jl.dimensions) d
   WHERE jl.entry_id = e.id AND NOT EXISTS (
     SELECT 1 FROM ledger.dimension_values v JOIN ledger.dimensions dm ON dm.id = v.dimension_id
      WHERE dm.key = d.key AND v.id::text = d.value AND v.status = 'active' AND dm.status = 'active');
  IF v_bad IS NOT NULL THEN RAISE EXCEPTION '%', v_bad USING ERRCODE = 'LG007'; END IF;

  -- 4. rates and base amounts (revaluation and reversal lines carry their base amounts already)
  IF e.kind NOT IN ('revaluation','reversal') THEN
    FOR l IN SELECT * FROM ledger.journal_lines WHERE entry_id = e.id ORDER BY line_no LOOP
      UPDATE ledger.journal_lines jl
         SET debit       = ledger.round_money(l.debit, l.currency_code),
             credit      = ledger.round_money(l.credit, l.currency_code),
             fx_rate     = coalesce(l.fx_rate, ledger.rate(l.currency_code, v_base, e.entry_date)),
             base_debit  = ledger.round_money(ledger.round_money(l.debit, l.currency_code)
                             * coalesce(l.fx_rate, ledger.rate(l.currency_code, v_base, e.entry_date)), v_base),
             base_credit = ledger.round_money(ledger.round_money(l.credit, l.currency_code)
                             * coalesce(l.fx_rate, ledger.rate(l.currency_code, v_base, e.entry_date)), v_base)
       WHERE jl.entry_id = e.id AND jl.line_no = l.line_no;
    END LOOP;
  END IF;
  UPDATE ledger.journal_lines SET entry_date = e.entry_date WHERE entry_id = e.id;

  SELECT count(*), count(DISTINCT currency_code), sum(debit), sum(credit), sum(base_debit), sum(base_credit)
    INTO v_n, v_ccys, v_dr, v_cr, v_bdr, v_bcr
    FROM ledger.journal_lines WHERE entry_id = e.id;
  IF v_n < 2 THEN RAISE EXCEPTION 'a journal entry needs at least two lines' USING ERRCODE = 'LG008'; END IF;

  -- 5. balance in the transaction currency when there is only one
  IF v_ccys = 1 AND v_dr <> v_cr THEN
    RAISE EXCEPTION 'entry does not balance: debits % ≠ credits %', v_dr, v_cr USING ERRCODE = 'LG008';
  END IF;

  -- 6. balance in base currency. Line-by-line conversion of a balanced foreign entry can
  --    leave a few minor units; that (and only that) goes to the rounding account.
  v_diff := v_bdr - v_bcr;
  IF v_diff <> 0 THEN
    v_tol := v_n * 0.5 * power(10::numeric, -(SELECT minor_units FROM ledger.currencies WHERE code = v_base));
    IF v_ccys = 1 AND (SELECT min(currency_code) FROM ledger.journal_lines WHERE entry_id = e.id) <> v_base AND abs(v_diff) <= v_tol THEN
      SELECT id INTO v_round FROM ledger.accounts WHERE entity_id = e.entity_id AND system_role = 'rounding';
      IF v_round IS NULL THEN RAISE EXCEPTION 'entity has no rounding account' USING ERRCODE = 'LG007'; END IF;
      INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, description, currency_code,
                                        fx_rate, base_debit, base_credit, entry_date)
      VALUES (e.tenant_id, e.entity_id, e.id, v_n + 1, v_round, 'Currency conversion rounding', v_base, 1,
              greatest(-v_diff, 0), greatest(v_diff, 0), e.entry_date);
      UPDATE ledger.journal_lines SET debit = base_debit, credit = base_credit WHERE entry_id = e.id AND line_no = v_n + 1;
      v_bdr := v_bdr + greatest(-v_diff, 0); v_bcr := v_bcr + greatest(v_diff, 0);
    ELSE
      RAISE EXCEPTION 'entry does not balance in %: debits % ≠ credits %', v_base, v_bdr, v_bcr USING ERRCODE = 'LG008';
    END IF;
  END IF;

  -- 7. number: row lock on the entity's journal series → gap-free with this transaction
  UPDATE core.numbering_series
     SET next_value = next_value + 1
   WHERE tenant_id = e.tenant_id AND key = 'ledger.journal:' || e.entity_id
  RETURNING prefix || lpad((next_value - 1)::text, pad, '0') INTO v_number;
  IF v_number IS NULL THEN RAISE EXCEPTION 'entity has no journal numbering series' USING ERRCODE = 'LG007'; END IF;

  UPDATE ledger.journal_entries
     SET status = 'posted', number = v_number, period_id = p.id, posted_at = now(), posted_by = ctx.current_user_id(),
         total_base = v_bdr, lock_override_reason = CASE WHEN p.lock_state = 'soft_locked' THEN p_lock_override_reason END
   WHERE id = e.id;

  INSERT INTO ledger.period_balances AS b (tenant_id, entity_id, account_id, period_id, currency_code,
                                           debit, credit, base_debit, base_credit, entries_count)
  SELECT e.tenant_id, e.entity_id, jl.account_id, p.id, jl.currency_code,
         sum(jl.debit), sum(jl.credit), sum(jl.base_debit), sum(jl.base_credit), 1
    FROM ledger.journal_lines jl WHERE jl.entry_id = e.id
   GROUP BY jl.account_id, jl.currency_code
  ON CONFLICT (tenant_id, account_id, period_id, currency_code) DO UPDATE
     SET debit = b.debit + EXCLUDED.debit, credit = b.credit + EXCLUDED.credit,
         base_debit = b.base_debit + EXCLUDED.base_debit, base_credit = b.base_credit + EXCLUDED.base_credit,
         entries_count = b.entries_count + 1, updated_at = now();

  RETURN v_number;
END $$;

-- Undo a posted entry with a mirror image dated p_date, at the original rate.
CREATE FUNCTION ledger.reverse_entry(p_entry uuid, p_date date, p_reason text, p_lock_override_reason text DEFAULT NULL)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE e ledger.journal_entries; v_new uuid := ctx.uuid_v7();
BEGIN
  PERFORM ctx.require_tenant_id();
  SELECT * INTO e FROM ledger.journal_entries WHERE id = p_entry FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'journal entry not found' USING ERRCODE = 'LT003'; END IF;
  IF e.status <> 'posted' THEN RAISE EXCEPTION 'only posted entries can be reversed' USING ERRCODE = 'LG001'; END IF;
  IF e.reversed_by_entry_id IS NOT NULL THEN RAISE EXCEPTION 'entry % is already reversed', e.number USING ERRCODE = 'LG001'; END IF;
  IF coalesce(length(trim(p_reason)), 0) = 0 THEN RAISE EXCEPTION 'a reversal needs a reason' USING ERRCODE = 'LG001'; END IF;

  INSERT INTO ledger.journal_entries (id, tenant_id, entity_id, entry_date, kind, description, source_type, source_id,
                                      posting_rule_version, reverses_entry_id, base_currency)
  VALUES (v_new, e.tenant_id, e.entity_id, p_date, 'reversal', 'Reversal of ' || e.number || ': ' || p_reason,
          e.source_type, e.source_id, e.posting_rule_version, e.id, e.base_currency);
  INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, description, currency_code,
                                    debit, credit, fx_rate, base_debit, base_credit, dimensions)
  SELECT tenant_id, entity_id, v_new, line_no, account_id, description, currency_code,
         credit, debit, fx_rate, base_credit, base_debit, dimensions
    FROM ledger.journal_lines WHERE entry_id = e.id;
  PERFORM ledger.post_entry(v_new, p_lock_override_reason);
  UPDATE ledger.journal_entries SET reversed_by_entry_id = v_new WHERE id = e.id;
  RETURN v_new;
END $$;

-- Period-end revaluation of foreign-currency monetary accounts at the closing rate;
-- marked to reverse the next day so the following period starts clean.
CREATE FUNCTION ledger.revalue(p_entity uuid, p_as_of date) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE
  v_base text; v_tenant uuid; v_new uuid := ctx.uuid_v7(); v_fx uuid;
  r record; v_n integer := 0; v_target numeric; v_diff numeric; v_net numeric := 0;
BEGIN
  PERFORM ctx.require_tenant_id();
  SELECT base_currency, tenant_id INTO v_base, v_tenant FROM ledger.entities WHERE id = p_entity;
  IF v_base IS NULL THEN RAISE EXCEPTION 'entity not found' USING ERRCODE = 'LT003'; END IF;
  SELECT id INTO v_fx FROM ledger.accounts WHERE entity_id = p_entity AND system_role = 'fx_unrealised';
  IF v_fx IS NULL THEN RAISE EXCEPTION 'entity has no unrealised FX account' USING ERRCODE = 'LG007'; END IF;

  INSERT INTO ledger.journal_entries (id, tenant_id, entity_id, entry_date, kind, description, base_currency, auto_reverse_on)
  VALUES (v_new, v_tenant, p_entity, p_as_of, 'revaluation', 'Foreign currency revaluation at ' || p_as_of, v_base, p_as_of + 1);

  FOR r IN
    SELECT b.account_id, b.currency_code, sum(b.debit - b.credit) AS foreign_balance, sum(b.base_debit - b.base_credit) AS carrying
      FROM ledger.period_balances b
      JOIN ledger.accounts a ON a.id = b.account_id AND a.is_monetary
      JOIN ledger.periods p ON p.id = b.period_id AND p.end_date <= (SELECT end_date FROM ledger.periods
                                 WHERE entity_id = p_entity AND kind = 'normal' AND p_as_of BETWEEN start_date AND end_date)
     WHERE b.entity_id = p_entity AND b.currency_code <> v_base
     GROUP BY b.account_id, b.currency_code
    HAVING sum(b.debit - b.credit) <> 0 OR sum(b.base_debit - b.base_credit) <> 0
     ORDER BY b.account_id, b.currency_code
  LOOP
    v_target := ledger.round_money(r.foreign_balance * ledger.rate(r.currency_code, v_base, p_as_of, 'closing'), v_base);
    v_diff := v_target - r.carrying;
    CONTINUE WHEN v_diff = 0;
    v_n := v_n + 1;
    INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, description, currency_code,
                                      fx_rate, base_debit, base_credit)
    VALUES (v_tenant, p_entity, v_new, v_n, r.account_id, 'Revalue ' || r.currency_code || ' balance ' || r.foreign_balance,
            r.currency_code, ledger.rate(r.currency_code, v_base, p_as_of, 'closing'), greatest(v_diff, 0), greatest(-v_diff, 0));
    v_net := v_net + v_diff;
  END LOOP;

  IF v_n = 0 THEN
    UPDATE ledger.journal_entries SET status = 'void' WHERE id = v_new;
    RETURN NULL;
  END IF;
  INSERT INTO ledger.journal_lines (tenant_id, entity_id, entry_id, line_no, account_id, description, currency_code,
                                    fx_rate, debit, credit, base_debit, base_credit)
  VALUES (v_tenant, p_entity, v_new, v_n + 1, v_fx, 'Unrealised exchange difference', v_base, 1,
          greatest(-v_net, 0), greatest(v_net, 0), greatest(-v_net, 0), greatest(v_net, 0));
  PERFORM ledger.post_entry(v_new);
  RETURN v_new;
END $$;

GRANT EXECUTE ON FUNCTION ledger.post_entry(uuid, text), ledger.reverse_entry(uuid, date, text, text),
  ledger.revalue(uuid, date) TO edu_runtime;

SET LOCAL ROLE edu_owner;

-- ---------------------------------------------------------------- reports
CREATE FUNCTION ledger.trial_balance(p_entity uuid, p_from date, p_to date, p_include_closing boolean DEFAULT false)
RETURNS TABLE (account_id uuid, code text, name text, type text, opening numeric, debit numeric, credit numeric, closing numeric)
LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  WITH t AS (
    SELECT a.id, a.code, a.name, a.type,
           coalesce(sum(b.base_debit - b.base_credit) FILTER (WHERE p.end_date < p_from), 0) AS opening,
           coalesce(sum(b.base_debit)  FILTER (WHERE p.start_date >= p_from AND p.end_date <= p_to AND (p.kind = 'normal' OR p_include_closing)), 0) AS debit,
           coalesce(sum(b.base_credit) FILTER (WHERE p.start_date >= p_from AND p.end_date <= p_to AND (p.kind = 'normal' OR p_include_closing)), 0) AS credit,
           coalesce(sum(b.entries_count), 0) AS n
      FROM ledger.accounts a
      LEFT JOIN ledger.period_balances b ON b.account_id = a.id
      LEFT JOIN ledger.periods p ON p.id = b.period_id
     WHERE a.entity_id = p_entity AND a.is_postable
     GROUP BY a.id, a.code, a.name, a.type)
  SELECT id, code, name, type, opening, debit, credit, opening + debit - credit FROM t WHERE n > 0 ORDER BY code
$$;

CREATE VIEW ledger.general_ledger WITH (security_invoker = true) AS
  SELECT l.tenant_id, l.entity_id, l.account_id, e.id AS entry_id, e.number, e.entry_date, e.kind, e.description AS entry_description,
         l.line_no, l.description, l.currency_code, l.debit, l.credit, l.fx_rate, l.base_debit, l.base_credit, l.dimensions,
         e.source_type, e.source_id, e.reverses_entry_id, e.reversed_by_entry_id
    FROM ledger.journal_lines l JOIN ledger.journal_entries e ON e.id = l.entry_id
   WHERE e.status = 'posted';
GRANT SELECT ON ledger.general_ledger TO edu_runtime;

-- Nightly invariant and release gate: balances equal the lines they summarise.
CREATE FUNCTION ledger.check_balances(p_entity uuid) RETURNS TABLE (problem text)
LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  WITH from_lines AS (
    SELECT l.account_id, e.period_id, l.currency_code, sum(l.debit) d, sum(l.credit) c, sum(l.base_debit) bd, sum(l.base_credit) bc
      FROM ledger.journal_lines l JOIN ledger.journal_entries e ON e.id = l.entry_id AND e.status = 'posted'
     WHERE l.entity_id = p_entity GROUP BY 1, 2, 3),
  stored AS (
    SELECT account_id, period_id, currency_code, debit d, credit c, base_debit bd, base_credit bc
      FROM ledger.period_balances WHERE entity_id = p_entity)
  SELECT 'period balance differs from posted lines for account ' || coalesce(f.account_id, s.account_id)
    FROM from_lines f FULL JOIN stored s USING (account_id, period_id, currency_code)
   WHERE (f.d, f.c, f.bd, f.bc) IS DISTINCT FROM (s.d, s.c, s.bd, s.bc)
  UNION ALL
  SELECT 'entry ' || e.number || ' does not balance in base currency'
    FROM ledger.journal_entries e JOIN ledger.journal_lines l ON l.entry_id = e.id
   WHERE e.entity_id = p_entity AND e.status = 'posted'
   GROUP BY e.id, e.number HAVING sum(l.base_debit) <> sum(l.base_credit)
  UNION ALL
  SELECT 'trial balance does not net to zero'
    FROM ledger.period_balances WHERE entity_id = p_entity
  HAVING coalesce(sum(base_debit - base_credit), 0) <> 0
$$;

GRANT EXECUTE ON FUNCTION ledger.trial_balance(uuid, date, date, boolean), ledger.check_balances(uuid) TO edu_runtime;
