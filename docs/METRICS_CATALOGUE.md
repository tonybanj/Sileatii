# Metrics Catalogue (governed metrics layer)

Every number on a dashboard, report, infographic pack or API comes from one entry here (ADR-0013/0014). Each metric has a single definition, a source in `analytics.*`, a grain, the permission needed to see it, and a minimum-data rule. If the rule isn't met, charts show **"Not enough data"** instead of a misleading number.

Conventions: `term` = academic term; amounts in tenant base currency; "active student" = enrolment status active on the as-of date.

## 1. Platform metrics (Super Admin; aggregates only, k ≥ 5)

| ID | Name | Definition | Source | Visual | Permission |
|---|---|---|---|---|---|
| P01 | Active tenants | Tenants with status active or grace | platform.tenant | KPI card + MoM trend | platform.kpi.read |
| P02 | Schools / campuses | Count by status | platform.v_tenant_kpis | KPI cards | platform.kpi.read |
| P03 | Students on platform | Sum of active students across tenants | v_tenant_kpis | KPI + area | platform.kpi.read |
| P04 | Staff, parents, active users (30-day) | Distinct users with a session in 30 days | identity sessions agg | KPI + line | platform.kpi.read |
| P05 | MRR | Sum of normalised monthly subscription value (per-student-per-term ÷ term months) | billing_saas | Line | platform.billing.read |
| P06 | ARR | MRR × 12 | billing_saas | KPI | platform.billing.read |
| P07 | Net revenue retention | (Start MRR + expansion − contraction − churn) ÷ start MRR, 12-month cohort | billing_saas | KPI + cohort grid | platform.billing.read |
| P08 | Trial → paid conversion | Trials converted ÷ trials ended in period | tenancy | Funnel | platform.kpi.read |
| P09 | Logo churn | Tenants cancelled ÷ tenants at start of period | tenancy | Line | platform.kpi.read |
| P10 | Schools by state / LGA | Count of schools by state and LGA (suppressed < 5 at LGA level) | v_geo_schools | **Choropleth map** with drill-down | platform.kpi.read |
| P11 | Plan mix & module adoption | Tenants per plan; % tenants using each module in 30 days | billing_saas, usage | Donut + stacked bar | platform.kpi.read |
| P12 | Fee volume processed | Sum of successful school-fee collections via platform gateways | pay.provider_transactions agg | Area + gateway split | platform.billing.read |
| P13 | Tenant health score | Weighted: logins, modules used, data completeness, payment status, open tickets (0–100) | v_tenant_kpis | Traffic-light grid | platform.kpi.read |
| P14 | Peak load heatmap | Requests per hour × weekday | observability | Heatmap | platform.ops.read |
| P15 | API p95 latency, error rate, queue depth, uptime | From Prometheus | observability | Gauges + series | platform.ops.read |
| P16 | Security posture | MFA adoption %, incidents, OpenSCAP score, open vulns by severity, audit-chain verified % | security_center | Scorecards + bar | platform.security.read |
| P17 | Messaging delivery & cost | Sent, delivered, failed, cost by channel | notifications agg | Bar + cost line | platform.ops.read |
| P18 | Support SLA | Tickets by category; % within SLA | support | Bar + gauge | platform.support.read |

## 2. School executive metrics (Proprietor / Principal)

| ID | Name | Definition | Visual | Min data | Permission |
|---|---|---|---|---|---|
| S01 | Enrolment | Active students; split boarder/day, gender, new/returning | KPI + **population-pyramid by class** | — | dash.exec.read |
| S02 | Enrolment trend | Active students at each term start, last 6 sessions | Line | 2 terms | dash.exec.read |
| S03 | Fees billed / collected / outstanding (term) | Sum of issued invoices; receipts applied; billed − collected − credited | **Gauge + waterfall** | — | fees.dash.read |
| S04 | Collection rate by class | Collected ÷ billed per class arm | Bar | — | fees.dash.read |
| S05 | Debtors ageing | Outstanding by 0–30/31–60/61–90/90+ days past due | Stacked bar | — | fees.dash.read |
| S06 | Daily collections | Receipts per day by channel | Line + channel split | — | fees.dash.read |
| S07 | Next-term collection forecast | Model: historical payment timing × billed (shows range) | Fan chart | 3 terms | fees.dash.read |
| S08 | Income vs expenditure | From ledger period balances by I&E account group | Grouped bar | — | finance.dash.read |
| S09 | Cost per student | Total expenditure ÷ average active students | KPI + trend | — | finance.dash.read |
| S10 | Payroll % of revenue | Payroll expense ÷ fee income | Gauge | — | finance.dash.read |
| S11 | Budget variance | Actual − budget by department | Diverging bar | — | finance.dash.read |
| S12 | Cash position | Bank + cash balances; 30/60/90-day forecast | KPI + line | — | finance.dash.read |
| S13 | Student attendance rate | Present ÷ expected sessions | **Calendar heatmap** + trend | — | attendance.dash.read |
| S14 | Staff punctuality | On-time clock-ins ÷ scheduled | Heatmap + trend | — | hr.dash.read |
| S15 | Chronic absence list | Students < 90% attendance in rolling 4 weeks | Table (drill) | — | attendance.dash.read |
| S16 | Grade distribution | Count of students per grade band, by subject/class | Histogram | 10 students | exams.dash.read |
| S17 | Subject performance | Mean score per subject vs previous term | **Radar** + bar | — | exams.dash.read |
| S18 | At-risk students | AI flag count with factors (advisory) | List + factor chips | 1 term | care.atrisk.read |
| S19 | External exam outcomes | WAEC/NECO credit pass rates, 5 credits incl. English & Maths | Line by year | 1 year | exams.dash.read |
| S20 | Boarding occupancy | Occupied beds ÷ beds per hostel | **Bed-map grid** + bar | — | boarding.dash.read |
| S21 | Exeat today | Out / due back / overdue | KPI trio + list | — | boarding.dash.read |
| S22 | Roll-call exceptions | Missing/late marks today and trend | Line + alert list | — | boarding.dash.read |
| S23 | Sick-bay visits | Visits per day (counts only for non-clinical roles) | Line | — | care.dash.read |
| S24 | Incidents by type | Counts (non-DSL roles see categories without names) | Bar | — | security.dash.read |
| S25 | House points race | Points per house this term | Animated bar race | — | activities.dash.read |
| S26 | Wellbeing trend | Mean check-in score by hostel (k ≥ 5) | Line | 5 responses | care.dash.read |
| S27 | Maintenance SLA | Open tickets by priority; % within SLA | Kanban count + gauge | — | maint.dash.read |
| S28 | Diesel & utilities | Litres, cost, generator hours vs grid | Combo chart | — | maint.dash.read |
| S29 | HR snapshot | Headcount, vacancies, on leave today, TRCN expiring in 60 days, vetting compliance % | KPI cards | — | hr.dash.read |
| S30 | Calendar strip | Days to closing/resumption; next holidays and events | Countdown + timeline | — | calendar.read |

## 3. Role dashboards (subset of above + operational)
| Role | Metrics |
|---|---|
| Bursar | S03–S06, S12, cash-up variance, reconciliation exceptions count, refunds pending |
| HR | S14, S29, payroll run status, leave calendar, expiring documents |
| Teacher | My classes' attendance (S13 own), score-entry progress %, today's timetable |
| House parent | S20 own hostel, S21, S22, sick-bay today (counts), wallet low balances |
| Security | Live gate traffic (in/out per hour), visitors on site, open alerts |
| Maintenance | S27, S28, preventive tasks due |
| Nurse | Visits today, medication due, allergy list for trips |
| DSL | Open cases by status, overdue actions (restricted) |

## 4. Parent & student infographics
| ID | Name | Definition | Visual |
|---|---|---|---|
| G01 | Term at a glance (per child) | Attendance %, fee balance, subject scores vs class average, behaviour points, next dates | Ring + bars + timeline card |
| G02 | Wallet spending | Spend by category and week | Donut + bar |
| G03 | Progress over terms (student) | Average and per-subject trend | Line |
| G04 | Strengths radar (student) | Subject percentiles | Radar |
| G05 | Attendance streak | Consecutive present days | Streak counter |

## 5. Exportable infographic packs
| Pack | Audience | Metrics | Restrictions |
|---|---|---|---|
| School at a Glance (termly) | Proprietor, board | S01–S05, S08, S13, S16, S17, S19, S20, S27 | No names, no RC |
| Term in Numbers | Parents newsletter | S01, S13 (school-wide), S19, S25, events | Aggregates only, k ≥ 5 |
| Board / investor pack | Owners | S02, S07, S08–S12, S19 | No RC |
| Platform monthly report | 247mobileNG | P01–P18 | Aggregates only |
