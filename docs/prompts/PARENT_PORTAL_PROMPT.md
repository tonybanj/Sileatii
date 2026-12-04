# BUILD PROMPT — Parent Portal & School–Parent Communication
### Module of the Sileatii multi-tenant School Platform · For Claude Code · v1.0

> **How to use:** This prompt extends `docs/MASTER_PROMPT.md`. It does not replace it. Every rule in `CLAUDE.md` applies: tenant isolation in three layers, the money rules, the hash-chained audit, Restricted-Child data, and tests as part of "done".
> Tell Claude Code: *"Read CLAUDE.md, docs/MASTER_PROMPT.md, docs/DECISIONS.md, docs/PERMISSIONS.md, docs/DATA_DICTIONARY.md and docs/prompts/PARENT_PORTAL_PROMPT.md. Write the Parent Portal plan (docs/phases/parent-portal-plan.md) and stop for approval."*

---

## 1. ROLE & GOAL

Act as a **Principal Software Architect, Django engineer, mobile product designer, and security & child-safeguarding specialist**.

Build the **Parent Portal**: one place, on web and on Android/iOS apps, where every parent and guardian can do the following.
1. **See each child's whole school life:** performance, attendance, welfare, boarding and activities.
2. **Pay and track fees and dues** with receipts and statements.
3. **Talk with the school** through logged, moderated, two-way channels.
4. **Receive every notice the school sends**, from routine reminders to **emergencies, which reach every parent on every channel until they acknowledge.**

Success means a parent with a basic Android phone on a weak connection can, in under 30 seconds, see what they owe, how their child is doing, and anything urgent from the school.

---

## 2. WHO USES IT

| User | Notes |
|---|---|
| **Parent / guardian** | Can have several children, possibly in **different schools on the platform** (one login, child switcher). |
| **Fee payer** (may differ from parent) | Sees fees and receipts only, if not also a guardian. |
| **Restricted guardian** | Court order or school decision. Sees **only** what the school allows (often fees only). Never sees location, timetable, exeat or contact details. |
| **Authorised pickup person** | Not a portal user by default; gets one-time pickup codes by SMS. |
| **School staff** | Use the School Admin console and Staff app to send, reply, approve and moderate. |

**Account linking rules** (from THREAT_MODEL.md):
- A parent **cannot self-link** to a child. The registrar verifies and creates the `guardian_link`.
- Onboarding happens by OTP invitation (AdhereHR invitation pattern) to the phone or email the school has on file.
- Changes to phone number, email or pickup rights need step-up verification and are audited. The school is alerted.

---

## 3. FEATURE SCOPE

### 3.1 Home / dashboard (per child, with a child switcher)
- **"Today" card:** attendance status today (present, late or absent, with time), boarders' roll-call status, timetable, bus status for day students, any open alert.
- **"Needs your action" list:** unpaid invoices, consent forms to sign, exeat requests awaiting parent OTP, surveys, unread urgent messages, expiring payment plans.
- **"Term at a glance" infographic** (METRICS_CATALOGUE G01): attendance ring, fee balance bar, subject scores against the class average, behaviour or house points, and countdown to closing and resumption.
- **Upcoming:** next PTA meeting, visiting day, exams, holidays, closing and resumption dates.
- Fast first paint on 3G (< 2 s), with cached last-known data offline and a "last updated" time shown.

### 3.2 Fees, dues & payments (uses the Finance module; never computes money itself)
- **Invoices:** term fees itemised (tuition, boarding, feeding, uniforms, books, exam fees, transport, excursions), with discounts shown (sibling, scholarship, early bird) and penalties explained.
- **Dues and levies:**
  - PTA levy, development levy, club dues, excursion fees, WAEC/NECO/JAMB registration.
  - Each due has a purpose, a deadline and an "optional" or "mandatory" flag.
  - PTA dues are held as a liability for the PTA (MASTER_PROMPT §5.2).
- **Pay:**
  - Card, bank transfer, USSD and POS through the gateway adapters (Paystack, Monnify/Moniepoint, Flutterwave, OPay).
  - Each child's **dedicated virtual account** is shown with copy, share and QR buttons.
  - Part payment, plus **payment plans** (instalments approved by the bursar).
  - Pay for several children in one checkout, with the allocation shown before paying.
- **Receipts:** instant on confirmation (webhook-driven, never on redirect alone), as PDF with a verification QR, and by email, SMS link or WhatsApp.
- **Statement of account** per child and per family: running balance, downloadable PDF, filter by session.
- **Payment status honesty:**
  - "Pending confirmation" until the webhook is matched.
  - Transfers that can't be matched automatically go to the bursar's exceptions queue, and the parent sees "Received, being confirmed by the bursary".
  - A parent can upload proof of payment (teller or transfer screenshot), which goes to the bursar for verification.
- **Reminders:** gentle-to-firm sequences configured by the school. Never more than one fee reminder a week per family unless the school sets a deadline campaign. **Fee reminders never mention the child's results.**
- **Results withheld for fees** (only if the school opts in): the parent sees a clear, respectful notice with the amount and a pay button. The child's portal never shows the reason.
- **Wallet / pocket money** (boarders and day students): top up, set a daily limit, block item categories, and see spending by day and category (G02). Low-balance alerts.
- **Refund requests** with status tracking (maker-checker in the bursary).
- **Tax / employer letters:** a downloadable "fees paid" letter for employer reimbursement.

### 3.3 Child performance & academics
- **Continuous assessment:** CA1, CA2, projects and assignments as they are approved by the HOD. Hidden until approved.
- **Results:** term results, cumulative (three-term) results, position (if the school shows it), subject teacher and principal comments, psychomotor and affective ratings.
- **Report cards:** PDF with a verification QR, an archive of all past terms, and share or print.
- **Progress charts:** trend per subject across terms, strengths radar (G03/G04), and comparison with the class average only (**never against named classmates**).
- **Assignments & homework:** due dates, submission status, teacher feedback. Optional daily digest.
- **Timetable & teachers:** class timetable, subject teachers (name and photo, contact only through the portal), form tutor.
- **External exams:** WAEC/NECO/BECE/JAMB/IGCSE registration status, candidate number, exam timetable, and results once uploaded.
- **Attendance:** calendar heatmap, per-period lateness, reasons, and an absence-reporting form ("my child is sick today", which reaches the form tutor and the attendance record).
- **Learning support:** extra-lesson or remedial sign-ups, a library loans list, and reading logs for primary pupils.
- **AI insight** (advisory, opt-in, explainable): for example, "Maths scores dropped in the last 3 assessments; the form tutor has been notified". It's shown only after a staff member has reviewed it.

### 3.4 Welfare, health & pastoral care (Restricted-Child data: need-to-know)
- **Sick-bay summaries:** date, a summary of the complaint, what was given, and whether the parent was called. Clinical detail stays with the nurse unless the nurse chooses to share it.
- **Immediate notification** when a child visits the sick bay with a moderate or severe flag, or is referred to hospital.
- **Medication consent:** give or withdraw consent for named medications and schedules, with the nurse acknowledging. Annual refresh.
- **Health profile** (parent-maintained, school-verified): allergies, conditions, emergency contacts, doctor, blood group (optional), with a yearly update reminder.
- **Immunisation records** and medical-check reminders.
- **Wellbeing:**
  - The house parent or counsellor can send a parent a pastoral note.
  - A parent can request a counselling appointment for their child.
  - Wellbeing **trends are never shown raw**, and counselling notes are **never** shown.
- **Behaviour:** merits, demerits and house points, detentions with reasons, and suspension due process (hearing invitation, written decision, appeal form).
- **Safeguarding (one-way, protective):**
  - A parent can **raise a concern** to the designated safeguarding lead through a protected form.
  - The parent receives an acknowledgement and a case reference. Case content is not shown back.
- **Anti-bullying report** form for parents.

### 3.5 Boarding life (boarders only)
- **Exeat / leave-out:**
  - Request, or approve a school-initiated exeat, with parent OTP.
  - Choose the authorised pickup person (with photo).
  - Get the **gate-pass code** (same code service as reunification and pickup codes; a QR version is optional for parents with the app) and live status ("left the gate 3:42 pm", "returned 6:10 pm").
  - Alerts if the child is overdue.
- **Visiting days:** book a slot, pre-register visitors (name, ID, vehicle), see a list of prohibited items, and get a visitor QR.
- **Hostel info:** hostel, room (not bed-mates' names), house parent contact through the portal, laundry schedule, meal menu and special diet confirmation.
- **Resumption checklist:** provisions, uniforms and bedding. Tick before resumption; the house parent confirms on arrival. Lost and found.
- **Phone-call schedule:** book a call slot with the child where the school runs scheduled calls.
- **Roll-call alerts:** if the child is missing at a roll call and isn't found within the school's escalation window, the parent is notified **after** the principal confirms. This avoids false alarms.

### 3.6 Day students & transport
- Bus route, stop, live bus location (when the GPS hook is active), "bus is 10 minutes away" alerts, and boarded/alighted scan notifications.
- **Pickup:** generate a **one-time pickup code** for a third party (driver, relative), valid for one day. The gate verifies it with a photo.
- **Late-pickup** notices and after-school club sign-out notifications.

### 3.7 Activities, events & consent
- Clubs and sports the child is in, achievements, awards and certificates, and the co-curricular transcript.
- **Events calendar:** PTA meetings, sports days, open days and excursions, with **RSVP** and add-to-calendar (iCal).
- **Digital consent forms:** excursions (with risk summary and fee), photography and media, medication, data processing and internships.
  - Signed with OTP.
  - Versioned and withdrawable.
  - A reminder is sent until the parent responds.
- **Photo gallery:** only photos where consent exists. A parent can request removal of any photo of their child.

### 3.8 Communication (logged, moderated, two-way)
- **Announcements / notice board:** school, section, class, hostel, house, club or bus-route audiences, with attachments, read receipts and pinned notices.
- **Messages with staff:**
  - Parent ↔ form tutor, subject teacher, house parent, bursary or principal's office.
  - **Office-hours rules** (out-of-hours messages are queued, with an auto-reply giving the expected response time).
  - SLA tracking on the school side, and escalation if there's no reply in 48h.
  - **All threads are logged and visible to the school's designated supervisors.** There is no private, unlogged adult–child channel anywhere, and parents never message students through the platform.
- **Parent ↔ parent:** **off by default.** If a school enables class-parent groups, they're moderated, phone numbers are hidden, and parents can report and mute.
- **PTA:** meetings, agendas, minutes, dues status, motions and **voting** (one vote per family per motion, audited), and an executive contact.
- **Surveys & feedback:** termly satisfaction survey, event feedback, anonymous options where the school allows.
- **Newsletters:** termly "Term in Numbers" infographic (METRICS_CATALOGUE §5), with aggregates only.
- **Appointments:** book a parent–teacher conference slot, a principal meeting, or a bursary meeting. Calendar invite and reminder.
- **Complaints & requests:** a tracked ticket (category, status, response, satisfaction rating), with escalation to the principal and then the proprietor.

### 3.9 School calendar & key dates
Resumption, closing, mid-term, holidays (federal, state, religious and school), exam windows and visiting days.
- Push reminders 7 days and 1 day before resumption and closing, including the fee balance and boarding checklist.
- Changes to dates trigger a **"Date changed"** notification to all affected parents.

---

## 4. NOTIFICATIONS & EMERGENCY ALERTS (the critical subsystem)

### 4.1 Notification classes

| Class | Examples | Channels | Parent can opt out? | Quiet hours |
|---|---|---|---|---|
| **EMERGENCY** | Lockdown, evacuation, fire, flood, security threat, school closure today, missing child (own child), serious injury or hospital referral (own child), disease outbreak | **Four-way, all at once:** SMS + WhatsApp + email (plus app push and in-app banner), **then a phone call** (IVR) to anyone not acknowledged after 10 min | **No** | **Ignored** |
| **URGENT** | Own child absent unexpectedly, sick-bay visit (moderate), exeat overdue, early closure, transport delay > 30 min, bus breakdown | **Four-way, all at once:** SMS + WhatsApp + email (plus push), **then a phone call** if not acknowledged after 30 min | No (channel choice only) | Ignored |
| **IMPORTANT** | Results published, fee deadline, consent needed, PTA meeting, date changes | **Four-way in order:** WhatsApp (or push if app installed) → SMS if not delivered within 15 min → email. No phone call | Channel choice | Respected |
| **ROUTINE** | Homework, newsletters, gallery, events, wallet low balance | Push / in-app / WhatsApp or email digest | Yes | Respected |

**The four-way chain.** Every school notice can reach a parent four ways: **SMS, WhatsApp, email, then a phone call**.
- For EMERGENCY and URGENT, the first three go out **together** (with app push), because waiting on one channel costs time. The phone call follows for anyone who hasn't acknowledged.
- For IMPORTANT, the chain runs **in order**, to save SMS cost, and stops as soon as one channel is delivered or read.
- Each school can tune the order and timings per class, except that EMERGENCY always uses all four.

The school chooses SMS fallback rules for IMPORTANT and ROUTINE notices to manage SMS cost. EMERGENCY and URGENT always go out regardless of the school's SMS credit balance: the platform allows a **negative SMS balance for emergency traffic** and bills it later.

### 4.2 Emergency broadcast workflow
1. **Trigger:** from the School Admin console, the Security app's "Emergency mode" (MASTER_PROMPT §3.9), or the API from an alarm integration.
2. **Two-person confirmation:** the initiator (principal, VP or security head) picks a **pre-approved template**, the audience (whole school, campus, section, class, hostel, bus route, or named students' families) and the instructions.
   - A **second authorised person confirms** within 60 seconds.
   - If nobody confirms within 60 seconds, the initiator may send with the "sole-sender override" (reason required, heavily audited).
   - **Drills** are clearly marked "DRILL — NO ACTION NEEDED" and go only to staff unless the school includes parents.
3. **Fan-out:** the audience is resolved to guardians. **Restricted guardians receive closures and general-safety messages only**, never location-specific instructions about the child. Every guardian is de-duplicated across children, and the message goes out on all channels at once through the outbox and dedicated high-priority Celery queues.
4. **Delivery targets** (for a school with 3,000 guardians):
   - Push sent within **30 s**.
   - SMS submitted within **2 min**, using **multiple SMS providers with automatic failover** (for example Termii primary, a second provider as backup).
   - WhatsApp within 2 min.
   - Email within 2 min (Amazon SES, high-priority headers).
   - **Phone call** (IVR text-to-speech in English, plus Yoruba, Hausa or Igbo where recorded) to any parent **not acknowledged after 10 min**, retried twice. If still unreached, they go on the staff call-down list.
5. **Acknowledgement:**
   - Every emergency message has **"I have received this"**, which works on all four channels: SMS reply `OK 4821`, WhatsApp quick-reply button, a one-click link in the email, phone-call keypress 1, or the app button.
   - Optional structured replies: "I am coming to pick up", "I need help", "Call me".
   - Acknowledgement stops further escalation for that parent.
6. **Live dashboard for the school:** sent, delivered, failed and acknowledged counts by channel and by class. A list of **unreached parents** with a call-down button (staff phone tree), and a timeline of updates.
7. **Updates & all-clear:** follow-up messages are threaded to the same incident. The **"All clear"** message is mandatory to close an incident.
8. **Reunification** (after evacuation or lockdown):
   - Each authorised guardian receives the pickup point and a **one-time reunification code**: a short code (for example `RU-4829-71`) sent by push, SMS, WhatsApp and the IVR call, so it works on any phone, including basic phones with no app or camera.
   - **Code pattern:** reuse the **AdhereHR gate-pass code pattern**, which is being built now. When it lands in `tonybanj/adherehr-cloud`, port its code format, generation, hashing, expiry and verification rules, record the port in `docs/PORTING_LOG.md`, and use the **same code service** for reunification codes, one-time pickup codes (§3.6) and exeat gate passes (§3.5). Until then, the minimum rules below apply:
   - **Code rules:**
     - One code per guardian per child per incident, single use.
     - Expires when the incident closes, or after 24 hours.
     - Stored only as a hash.
     - 6+ random digits plus a check digit, so a mistyped code is caught.
     - Entry is rate-limited, and the system locks after 5 wrong attempts at a reunification desk.
   - **At the desk:**
     - Staff type in the code, or the guardian reads it out.
     - The staff app shows the guardian's **photo** and the child's photo and name.
     - Staff check the guardian's photo ID, then confirm.
     - The system records which child went to which guardian, when, and the staff member who released them.
   - **Who is accepted:** only guardians with `can_pickup`, or a person holding a parent-issued one-time pickup code (§3.6), and only after the staff ID check. **Restricted guardians are never issued a reunification code.**
   - **Lost code:** a parent who lost or never received the code can be released only through a supervised manual check (photo ID matched to the guardian record, plus principal or VP approval). This is logged as an exception.
9. **Afterwards:** an incident report with timings, delivery stats and acknowledgement rates, kept in the audit chain. A lessons-learned form. Termly **drill reports** for compliance.

### 4.3 Individual-child alerts (sent to that child's guardians only)
| Event | Class | Rule |
|---|---|---|
| Absent without notice by 09:00 | URGENT | Only if the parent hasn't already reported an absence |
| Late arrival | IMPORTANT | School option |
| Gate exit outside schedule (day students) | URGENT | |
| Exeat left / returned / overdue | URGENT (overdue) / IMPORTANT | |
| Missing at roll call, after principal confirms | EMERGENCY | Never automatic, to avoid false alarms |
| Sick-bay visit: mild / moderate / severe or hospital referral | ROUTINE digest / URGENT / EMERGENCY | The nurse sets the severity |
| Incident involving the child (injury, fight) | URGENT | Wording reviewed by the VP before sending |
| Suspension or disciplinary hearing | IMPORTANT | With due-process documents |
| Bus boarded / alighted | ROUTINE (on by default for nursery and primary) | |
| Result or report card published | IMPORTANT | |
| Fee receipt confirmed | IMPORTANT | |

### 4.4 Channels & reliability engineering
- **Channels:**
  - **SMS:** provider adapters with failover, for example Termii plus a second provider.
  - **WhatsApp:** WhatsApp Business Platform (Cloud API) through Meta or an approved provider, with pre-approved templates.
  - **Email:** Amazon SES.
  - **Phone call:** voice/IVR provider with text-to-speech and keypress capture.
  - **App:** FCM (Android) and APNs (iOS) push, with **critical / time-sensitive** interruption levels for EMERGENCY where the OS allows, plus the in-app inbox with a persistent banner.
  - Every provider sits behind one `Channel` interface, so it can be swapped.
- **Contact health:**
  - The system tracks each parent's reachable channels (app installed, push token valid, last SMS delivered, WhatsApp opt-in, email bounces).
  - A **"Reachability score"** per family is shown to the school, with a **pre-term contact verification drive** ("confirm your number" OTP).
- **Templates:** an emergency template library (lockdown, evacuation, closure, weather, outbox outage, epidemic) in English, Yoruba, Hausa, Igbo and French. It's pre-approved by the school, with variables only (no free-text edits during a crisis, beyond a 160-character "additional instructions" field).
- **Throttling & cost:** per-tenant rate limits on routine traffic. Emergency traffic bypasses tenant limits and uses dedicated queues and worker pools.
- **Idempotency:** each (incident, guardian, channel) is sent once; retries reuse the same message ID.
- **If the platform is degraded:**
  - The school has an **"emergency SMS via backup path"**: the platform keeps a pre-exported, encrypted guardian phone list per school, refreshed daily.
  - The school app can send through the device's own SMS as a last resort (staff app, permission-gated).
- **Load test:** 50 schools sending an emergency in the same minute (a city-wide event) must meet the targets in §4.2.

### 4.5 Four-way two-way messaging (SMS, WhatsApp, email, phone call)
Parents can **reply and start conversations on whichever channel they use**, and everything lands in **one logged thread** in the portal. Staff answer from the portal, and the reply goes back on the parent's channel.

**WhatsApp**
- **School WhatsApp number:** each school (tenant) has its own verified WhatsApp Business number and display name, or uses the platform's shared number with the school's name in every template.
- **Opt-in:** recorded at onboarding (NDPA consent) and changeable in Settings. Parents can text `STOP` to opt out of non-emergency WhatsApp.
- **Outbound:**
  - Pre-approved **templates** for notices, reminders, receipts, results-published and emergencies.
  - Free-form replies only inside WhatsApp's 24-hour customer-service window, as the platform rules require. The system tracks the window per conversation and falls back to a template outside it.
- **Inbound:**
  - A parent's WhatsApp message is matched to their verified phone number. It opens or continues a thread with the right department (form tutor, bursary, boarding, front desk), routed by a short menu or keywords.
  - Messages from unknown numbers go to a front-desk queue, and are never matched to a child automatically.
- **Self-service menu (WhatsApp assistant):** `1` fee balance, `2` pay fees (secure payment link), `3` latest results, `4` attendance today, `5` report absence, `6` talk to the school, `OK` acknowledge alert.
  - Answers come from the same selectors and permissions as the portal.
  - The menu offers a **step-up OTP** before showing results or the fee balance on a new device or number.
- **Attachments:** parents can send proof-of-payment images and documents. These are virus-scanned and attached to the thread or the bursary exceptions queue.
- **No RC data in WhatsApp bodies** (same rule as SMS): health or safeguarding updates say *"Please open the app or call the school about Ada"*.

**SMS**
- Two-way through the provider's inbound number or short code.
- Replies are threaded the same way, with keywords (`BAL`, `RESULT`, `ABSENT`, `OK`, `STOP`) for parents with basic phones.

**Email**
- Each thread has a unique reply-to address (`reply+<token>@school-domain`).
- Inbound email goes through SES receiving with SPF/DKIM/DMARC checks, is stripped of quoted history, and is threaded.

**Phone call**
- Outbound IVR for alerts, with keypress acknowledgement.
- Inbound: a school hotline number with IVR menu options for "report absence" and "talk to the front desk", plus voicemail.
- Calls are logged to the thread with duration and outcome. Voicemail is transcribed (advisory) and the recording is kept per the retention policy.

**Rules for all four channels**
- Office hours, auto-replies and SLA tracking apply as in §3.8.
- Every inbound and outbound message, on every channel, is stored and visible to the school's supervisors, with no private channels.
- Staff never use their personal WhatsApp or phone. The school's number is used through the platform, so conversations stay with the school when staff leave.
- **Cost controls:** per-school credit wallets for SMS, WhatsApp and calls, with usage dashboards and low-credit alerts. Emergency traffic is never blocked by low credit (§4.1).

### 4.6 Preferences
Parents choose channels per class (except EMERGENCY and URGENT), language, quiet hours, and digest frequency. They can add up to **3 extra contacts** per family (for example a second parent or a relative) for EMERGENCY only. The school verifies these, and they don't get portal access.

---

## 5. SECURITY, PRIVACY & SAFEGUARDING REQUIREMENTS
- **Authentication:**
  - Phone number + OTP or password, with **passkeys** offered.
  - Device binding for the app, with biometric unlock on the device.
  - **Step-up** (re-verification) for payments over a threshold, changing contacts or pickup rights, approving an exeat, and signing consents.
  - Mitigations for SIM-swap fraud on SMS OTP: re-verify the device after a SIM change where the provider signals it; new-device login alerts to the other guardian.
- **Authorisation:** parent ↔ child relationship rules (ADR-0020). The restricted-guardian flag is enforced in selectors **and** in database policies. The leakage suite and permission matrix must include parent cases, for example:
  - Parent A can't see child B.
  - A restricted guardian can't see location data.
  - A fee payer can't see results.
- **Data classes:** health, counselling and safeguarding are RC; the parent sees only school-released summaries. No RC data goes in push or SMS bodies: those say *"Please open the app for an update about Ada"*, never the diagnosis.
- **Messages:** retained per DATA_DICTIONARY, moderated, with abuse reporting. Parents can block nobody on the school side, but the school can restrict an abusive parent's messaging, with an audit trail.
- **Payments:** no card data touches our servers. Receipts appear only after verified webhooks. Each pay link is tied to one invoice and one family.
- **Exports:** a parent can download all their family's data (NDPA data-subject request) from Settings.
- **Accessibility & inclusion:** WCAG 2.1 AA, large-text mode, simple language, multilingual UI (English, Yoruba, Hausa, Igbo, French), **low-data mode**, and an **SMS-only parent mode** for families without smartphones (key info and fee balance by SMS, plus USSD-style SMS keywords such as `BAL`, `RESULT`, `OK`).

---

## 6. TECHNICAL DESIGN (fits the existing architecture)
- **Apps:** `parent_portal` (views, selectors, BFF API), `comms` (announcements, threads, surveys, PTA), `notifications` (classes, templates, channel adapters, preferences, delivery log), `incidents` (emergency broadcast, acknowledgement, reunification), `consents`. It reuses `finance_fees`, `payments_ng`, `wallet`, `exams`, `attendance`, `boarding`, `health`, `behaviour` and `activities` through their `selectors`/`services` only.
- **Web:** Django + HTMX + Alpine + Tailwind (ADR-0010), mobile-first, PWA with offline cache of the last dashboard.
- **Mobile:** native Android (Kotlin/Compose) and iOS (SwiftUI) on `/api/v1/parent/...`, with push token registration and critical-alert entitlement (iOS) requested by the school's app listing.
- **API endpoints** (examples):
  - `GET /api/v1/parent/children`
  - `GET /children/{id}/dashboard`
  - `GET /children/{id}/results?term=`
  - `GET /children/{id}/attendance?from=&to=`
  - `GET /families/me/invoices`
  - `POST /payments/checkout`
  - `GET /families/me/statement`
  - `POST /exeats/{id}/approve` (step-up)
  - `GET /inbox`
  - `POST /threads/{id}/messages`
  - `POST /incidents/{id}/ack`
  - `POST /consents/{id}/sign` (step-up)
  - `PUT /me/notification-preferences`

  All are tenant-scoped, relationship-checked and audited; drf-spectacular generates the OpenAPI spec.
- **Data model additions:**
  - `notification` (class, template, payload refs, no RC), `channel_route` (per-school chain order and timings), `inbound_message` (channel, provider id, sender, matched guardian, thread), `whatsapp_window` (conversation, expires_at), `call_log` (direction, duration, keypress, recording ref)
  - `delivery` (channel, provider, status, attempts, timestamps)
  - `acknowledgement`
  - `incident`, `incident_update`, `incident_audience`, `reunification_event`
  - `contact_point` (phone, email, push token, verified_at, health)
  - `notification_preference`, `emergency_contact`
  - `consent_form`, `consent_response`
  - `thread`, `message`, `message_flag`
  - `appointment_slot`, `booking`
  - `pta_motion`, `pta_vote`, `survey`, `survey_response`
  - `complaint_ticket`
- **Queues:** `emergency` (dedicated workers, highest priority), `urgent`, `default` and `bulk`. Provider adapters sit behind one interface with circuit breakers and failover.
- **Metrics** (add to METRICS_CATALOGUE): emergency delivery time p50/p95 per channel, acknowledgement rate at 5/10/30 min, family reachability %, parent app adoption %, message response SLA, fee payments via portal %, consent completion %.

---

## 7. TESTS & ACCEPTANCE CRITERIA
- **Permissions & leakage:** parent cases are added to the matrix and the leakage suite, including restricted-guardian, fee-payer-only, multi-school parent and estranged-parent scenarios.
- **Emergency E2E:**
  1. The initiator selects a template, a second person confirms, and the message fans out to 3,000 synthetic guardians.
  2. Push is sent in 30 s and SMS is submitted in 2 min (provider mocks with latency and failure injection).
  3. Failover kicks in when the primary SMS provider fails.
  4. IVR is queued for parents unacknowledged at 10 min.
  5. The parent acknowledges by app, SMS keyword and IVR.
  6. The dashboard counts match the delivery log.
  7. The all-clear closes the incident.
  8. The audit chain records every step.
- **No RC data** in any push, SMS, WhatsApp or email body (automated content check on templates and rendered messages).
- **Payments:** the receipt appears only after a matched webhook. A redirect without a webhook shows "pending". Overpayment and part payment display correctly, with the amounts taken from the ledger.
- **Quiet hours** respected for ROUTINE and IMPORTANT and ignored for EMERGENCY and URGENT. Opt-out impossible for EMERGENCY.
- **Four-way chain:** EMERGENCY reaches a parent with only SMS, only WhatsApp or only email, and phones the parent at 10 min if they haven't acknowledged. IMPORTANT stops the chain once one channel is delivered. A parent's reply on SMS, WhatsApp, email or phone lands in the same thread, staff reply from the portal, and the answer returns on the parent's channel. Outside WhatsApp's 24-hour window the system falls back to a template.
- **Codes:** reunification, pickup and gate-pass codes are single-use, expire, are stored hashed and lock after 5 wrong attempts. A restricted guardian is never issued one.
- **Low-bandwidth:** dashboard < 150 KB transferred on first load after cache; usable on a 3G profile in Playwright.
- **Accessibility:** axe checks pass on all parent pages.
- **Load:** 50 concurrent school emergencies meet the delivery targets on staging.

---

## 8. DELIVERY ORDER (within the master phases)
1. **With Phase 1 Step 5:** notification service core, channel adapters (push, SMS with failover, email, WhatsApp), preferences, contact health.
2. **With Phase 2:** fees, dues, payments, receipts, statements, wallet in the portal.
3. **With Phase 3:** dashboard, attendance, calendar, absence reporting, announcements, messaging.
4. **With Phase 5:** emergency broadcast, acknowledgement, IVR, reunification, exeat, visiting days, pickup codes, transport alerts.
5. **With Phase 6:** results, report cards, assessments, progress infographics.
6. **With Phase 7:** health, welfare, behaviour, safeguarding concern form, consents, activities, PTA, surveys, complaints, appointments.

The **emergency subsystem is a release blocker:** no school goes live on the platform until §4.2 passes its E2E and load tests.

## 9. FIRST INSTRUCTION TO CLAUDE CODE
> Produce `docs/phases/parent-portal-plan.md` covering:
> - the data model (ERD additions in Mermaid);
> - API list;
> - the notification class matrix as config;
> - the emergency sequence diagram;
> - permission-matrix additions;
> - threat-model additions (SIM swap, false alarms, notification spoofing, estranged parent);
> - metrics;
> - the test plan.
>
> Then stop for approval.
