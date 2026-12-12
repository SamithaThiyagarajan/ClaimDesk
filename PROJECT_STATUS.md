# ClaimDesk — Project Status

Updated: 12 Dec 2026 (Level 2 deterministic triage engine integrated end-to-end;
uncommitted, awaiting review).

## What ClaimDesk is

A car-insurance claims product for the ACKO AI-led Buildathon with two
independent frontends (customer, ops) over one shared FastAPI backend and
SQLite database. Goal: Level 1 (ship the app) with a clean upgrade path to
Level 2 (automated triage).

## Completed functionality

### Stage A — foundation (committed: `57919e6`)
- 6 SQLAlchemy tables: policies, garages, claims, estimate_lines, audit_events, notifications
- First-startup seeding from `data/seed_claims.json` (13 claims, exact fields
  including approved amounts and SLA timestamps); restart never overwrites
- Transactional `POST /api/admin/reset` to exact seed state
- Claim filing with full validation (enums, dates, references, non-negative amounts),
  collision-safe ID generation, duplicate 409, B1 missing-document calculation
- Central IST clock (second precision, no timezone suffix) with `CLAIMDESK_NOW` test override
- Policy lookup (policy number + registration, friendly 404/400, expiry-tolerant) and garage listing
- CORS for localhost:3000 and localhost:3001

### Stage B — ops desk + customer tracking (uncommitted, this change set)
- Ops queue: search (claim ID / policy no), filters (status, type, flags), sorting
- **Priority ordering (Stage C)**: overdue reviews (>48h in status, organizer's
  S3 threshold) → other review decisions → settlement tasks →
  customer-dependent → terminal; longest-waiting first within each group
- Claim detail: full claim + policy + vehicle + garage + declarations +
  documents + estimate + flags + complete audit history + the engine's
  triage decision (Level 2)
- Controlled status transitions (matrix in `backend/app/constants.py`), optimistic
  locking via `expected_status` (409 on stale), mandatory rejection reason,
  automated statuses not manually assignable, terminal states fully blocked
- Document checklist submission (customer requests verified against the claim's
  policy); completing the checklist re-runs the triage engine (Level 2 —
  see below; Level 1 moved DOCS_PENDING → MANUAL_REVIEW provisionally)
- Ops notes (private by default, explicit customer sharing) and estimate replacement
- Customer tracking `GET /api/claims/{id}/track?policy_no=`: ownership check,
  customer-safe fields only, per-status plain-language messages and next steps,
  customer-visible timeline only, no invented history for seed claims
- `GET /api/meta`: claim types, required documents, document names, part types,
  statuses, transition matrix — frontends never hard-code business rules
- Clock changed to real current IST time (demo-realistic timestamps)

### Stage D — customer filing app (`customer-app/`, React + Vite on :3000)
- Landing page with two actions — **File a claim** (primary) and **Track a claim**
- Guided 6-step wizard in the customer's order: claim type first → policy
  verification → incident → garage & estimate → documents → review → submit
- Policy verification via `GET /api/policies/lookup`: policy + vehicle + IDV +
  cover dates + zero-dep + NCB displayed automatically on success; friendly
  400/404 handling; expired policies still viewable (activity is Level 2's job)
- Registration normalization identical to the backend (uppercase, spaces
  stripped, dashes kept); the normalized value is what gets filed, so filing
  cannot fail after a successful lookup
- Incident step: date (future dates blocked against IST "today"; policy dates
  never checked client-side), description, the three neutral declaration
  questions (never preselected), cause options (`collision`,
  `mechanical_breakdown`, plus honest free-text `theft`/`flood` for types where
  collision would be false — the contract defines cause as free text)
- Garage step from `GET /api/garages` with cashless (network) vs reimbursement
  (non-network) explanations that promise no zero-expense outcome; repair
  estimates use customer-friendly part labels mapped to `/api/meta` part types;
  estimates skippable (empty list — contract-allowed)
- Theft: repair-estimate UI skipped entirely (`estimate: []`, nothing
  fabricated); declarations still collected because the contract requires all
  four keys for every claim (practice claim PC-5)
- Document checklist rendered from `/api/meta` per claim type; submission
  allowed with documents missing (B1: DOCS_PENDING + missing list returned)
- Review screen shows every section with edit links, **explicitly lists the
  required documents still missing, and reassures the customer they can submit
  now and provide them later**
- Submit guarded against double-firing while pending; success screen shows
  claim ID (copyable), status, missing documents and next steps
- **Track a claim** (`TrackClaim.jsx`): claim ID + policy number →
  `GET /api/claims/{id}/track`; backend's `status_message` rendered as the
  headline with its `next_steps` (all 10 statuses supported incl. Level 2 —
  no business rules duplicated client-side)
- Missing documents shown as a checklist; customers confirm document
  identifiers via `POST /api/claims/{id}/documents` (customer + policy_no);
  tracking is re-fetched after submission so status, checklist and timeline
  update immediately
- Timeline renders only backend-provided `timeline` events (customer-visible
  audit events); empty state when there is no history — never invented
- Financial figures shown only when the customer-safe API provides them:
  repair estimate total when > 0, approved amount only after approval/settlement
- 404 (unknown claim) and 403 (someone else's policy) both render the same
  friendly message — "We couldn't find a claim matching those details." — so
  the screen can't be used to probe claim IDs (API codes remain distinct)
- CUSTOMER_CONFIRMATION_PENDING shows an explanatory notice instead of a
  button: the backend has no customer confirmation endpoint, so no action is
  offered that the API does not support
- Terminal statuses (from `/api/meta` `terminal_statuses`) hide the document
  submission UI with a contact-support note (the API would 409)
- Filing success screen has a **Track this claim** button that opens tracking
  with claim ID + policy number prefilled and the search auto-run
- Back navigation never loses input; whole wizard state survives a refresh
  (sessionStorage); every business value (types, documents, part types) comes
  from `GET /api/meta` — no duplicated business rules

### Stage E — ops desk (`ops-app/`, React + Vite on :3001)
- **Queue**: backend default `attention` ordering preserved (overdue reviews
  first → reviews → settlements → customer-dependent → terminal); search
  (claim ID / policy), status + type filters from `/api/meta`, flag filter
  (text input per the API contract, plus one-click chips derived from loaded
  rows), attention/newest/oldest sorting, 25-per-page pagination, manual
  refresh for newly filed claims; loading / empty / error states
- Time in status displayed from the API's `hours_in_status` (emphasised for
  review statuses); **no SLA threshold hard-coded** — the backend owns the
  48h rule and the ordering
- Queue columns: claim ID, policy + holder, type, status pill, flags,
  missing-docs count, gross estimate total, time in status, reported time
- **Claim detail** (opens from any row; queue stays mounted so filters and
  page survive going back): policy + vehicle, incident + declarations,
  garage (network/reimbursement), submitted vs missing documents, estimate
  breakdown, triage decision card (matched rule, reason, per-line
  depreciation breakdown), risk flags, notification outbox,
  estimated payable / approved amount shown only when the backend has
  calculated them, full audit history with actor + event type +
  "Internal only" / "Visible to customer" badges
- **Status actions**: targets read live from `/api/meta`
  `status_transitions` (matrix never re-implemented); every update sends the
  on-screen status as `expected_status`; 409 explains that the claim changed
  and refreshes the detail automatically; rejection reason required
  client-side when target is REJECTED; automated statuses are simply not
  offered because the matrix never targets them
- **Notes**: private by default ("Internal only") with an explicit
  "Visible to customer" checkbox and live wording of what will happen
- **Estimate editor**: full replacement via `PUT /api/claims/{id}/estimate`
  with add/remove lines and part types from `/api/meta`
- **Terminal claims** (from `/api/meta` `terminal_statuses`): all mutation
  forms replaced by a terminal notice — no unsupported actions offered
- Root `start-all.cmd` / `start-all.ps1` start backend + both frontends in
  three windows; root `README.md` documents the 3-command startup

### Level 2 — deterministic triage engine (uncommitted, this change set)

**Pure engine** (`backend/app/engine/engine.py`): `evaluate_claim(*, claim,
policy, garage_network, other_claims, now=None)` → `EngineDecision` (status,
rule id, reason, flags, missing documents, estimated payable, NCB at stake,
notification template names, full financial breakdown). No database, no clock
call, no persistence inside evaluation; `Decimal` money; single
`ROUND_HALF_UP` at the final payout. Verified standalone before integration:
7/7 practice claims match `practice_expected.json` and all 6 seed approved
amounts are reproduced exactly from claim + policy data.

**Rules implemented** (organizer PDFs authoritative):
- R1 policy inactive → REJECT_RECOMMENDED (POLICY_INACTIVE, payout 0)
- R2 exclusions (no licence / alcohol / commercial use / mechanical-electrical
  breakdown / wear and tear, cause-normalized) → REJECT_RECOMMENDED (EXCLUSION, payout 0)
- R3 missing documents → DOCS_PENDING (provisional payout still calculated)
- R4 theft | TOTAL_LOSS (>75% IDV, non-theft) | HIGH_VALUE (payout > ₹100000) → SENIOR_REVIEW
- R5 EARLY_CLAIM (<15d from policy start) | LATE_INTIMATION (reported >7d
  after incident) | DUPLICATE_SUSPECTED (±3d, excluding rejected/auto-closed
  siblings) → MANUAL_REVIEW
- R6 payout < NCB at stake (NCB% × premium) → CUSTOMER_CONFIRMATION_PENDING + NCB_ADVISORY
- R7 payout ≤ ₹25000 AND network garage → FAST_TRACK_APPROVED (+APPROVED notification)
- R8 everything else → MANUAL_REVIEW
First match wins. Payout: per-line depreciation (metal by full months since
first registration, bands 0/5/10/15/25/35/40%; plastic 50, rubber 50,
fibreglass 30, glass 0, paint 25, labour 0), zero-dep addon suppresses
depreciation until 2 approved claims exist in the policy year
(ZERO_DEP_EXHAUSTED), minus ₹1000 deductible, capped at IDV, floor 0; theft
pays IDV − deductible with no depreciation.

**Integration** (`services/evaluation_service.py` — the only DB↔engine bridge):
- `create_claim` runs triage in the same transaction as the claim insert;
  the filing response carries the engine's status/flags/payout/missing docs
  and the queued B4 notification templates.
- Re-evaluation triggers: document checklist completion (`workflow_service`)
  and estimate replacement. Only automation-owned statuses may move
  (DOCS_PENDING, FAST_TRACK_APPROVED, CUSTOMER_CONFIRMATION_PENDING);
  human-held review states (MANUAL_REVIEW, SENIOR_REVIEW,
  REJECT_RECOMMENDED) get fresh financials/flags but never move;
  APPROVED/terminal claims are never re-evaluated.
- Persisted per evaluation: claim fields (`matched_rule_id`,
  `decision_reason`, `decision_breakdown` — additive columns via a startup
  `_migrate_additive()` migration, existing DBs keep all data), an
  ops-only TRIAGE audit event (full explainable decision), and B4 outbox
  rows (ACK on every new claim; DOCS_MISSING / APPROVED / NCB_ADVISORY on
  the corresponding outcomes; **nothing automatic for
  REJECT_RECOMMENDED** — a human confirms rejections).
- Customer safety: `GET /api/claims/{id}/track` never exposes flags, rule
  id, reason or breakdown; the payout figure appears only where the rules
  tell the customer the amount (fast-track approval, NCB advisory);
  DOCS_PENDING provisional payouts stay private.

**UIs**: ops detail shows a Triage decision card (rule pill, reason,
per-line depreciation breakdown, deductible, vehicle age, NCB stake,
payable) and the notification outbox; customer filing success screen shows
fast-track/NCB payouts with careful wording and neutral
REJECT_RECOMMENDED copy; tracking shows the engine payout + NCB at stake
where the backend exposes them.

**Not done yet (next pass)**: SLA job S1–S3 + `POST /api/admin/run-sla`
(contract required; scheduling deferred by user); seed claims stay
unevaluated by design (flags/rule fields null) — evaluation runs on new
claims and re-evaluation triggers only.

### Level 2 — SLA job (rules B5) + scheduler (uncommitted, this change set)

`services/sla_service.py` implements the contract table exactly, one action
per claim per run, evaluated S1 → S2 → S3:
- **S1** DOCS_PENDING, < 3 reminders, ≥ 72h since last reminder (or since
  `status_updated_at` if none) → REMINDER outbox (customer), `reminders_sent`
  += 1, `last_reminder_at` = supplied now, customer-visible audit event;
  `status_updated_at` deliberately untouched (it backs the S2 clock).
- **S2** DOCS_PENDING, 3 reminders sent, ≥ 15 days since `status_updated_at`
  → AUTO_CLOSED (terminal), AUTO_CLOSED outbox (customer), customer-visible
  audit event.
- **S3** MANUAL_REVIEW / SENIOR_REVIEW, **more than** 48h since
  `status_updated_at` → SLA_BREACH outbox to the **ops lead only**, internal
  audit event (`visible_to_customer=false`; never on the customer timeline).

`POST /api/admin/run-sla {"now"}` returns exactly
`{"actions": [{"claim_id", "action": REMINDER_SENT|AUTO_CLOSED|SLA_BREACH}]}`
(only claims actioned this run); `now` is required, malformed values → 422.
Every timestamp written is the supplied `now` (deterministic). Implementation
decisions where the contract is silent: one action per claim per run;
reminders never touch `status_updated_at`; S3 deduplicated per status stay
(no repeat while a breach notification exists with
`created_at >= status_updated_at` — ops moving the claim starts a new stay).

**Scheduler** (`services/scheduler_service.py`): background daemon thread,
OFF by default (`CLAIMDESK_SCHEDULER=on` enables; interval
`CLAIMDESK_SCHEDULER_MINUTES`, default 15, floor 5) so tests and the official
checker are never disturbed; waits a full interval before the first run
(never executes at startup); uses the centralized IST clock and the same
serialized service as the endpoint (process-wide lock prevents overlapping
runs); a failing run is logged and rolled back without killing the server.
Reset clears all generated notifications/audit/SLA state and restores the
seed's reminder counts and timestamps.

Verified: 19 dedicated tests (exact boundaries: 72h ±1s, 15d ±1s, 48h ±1s,
max reminders, repeated runs, terminal blocking, privacy, reset, scheduler
config); seed run at `2026-12-12T18:00:00` produces exactly
CL-0111 REMINDER_SENT, CL-0113 AUTO_CLOSED, CL-0115 SLA_BREACH (and no
action for CL-0112/0114/0116); an immediate repeat produces no duplicates;
official checker 7/7 with the SLA smoke answering 3 actions.

## Architecture

```
customer app (React:3000)          ─┐
ops app (React:3001)                ┼─> FastAPI backend (:8000) ─> SQLite (backend/claimdesk.db)
check_practice.py (judges)         ─┘         │
                                       routes -> services -> models (modular monolith)
                                       backend/app/engine/: PURE rules engine
                                       (no DB, no clock, no persistence) —
                                       audit_events: append-only, written in the
                                       same transaction as every change
```

- Backend package: `backend/app/` — `config.py`, `clock.py`, `constants.py`
  (every business enum + transition matrix + SLA threshold, each with its
  source citation), `database.py`, `models/`, `schemas/`, `services/`,
  `routes/`, and `engine/` (pure deterministic triage).
- API contract for frontends: **`API.md`** (use this when building the UIs).
- Judge contract unchanged: `POST /api/claims` returns exactly
  `{claim_id, status, flags, estimated_payable_inr, missing_documents, notifications}`.

## How to run

One-time setup:

```bash
pip install -r requirements.txt
npm install --prefix customer-app
npm install --prefix ops-app
```

Start all three apps (Windows):

```bash
start-all.cmd                    # backend + customer + ops in three windows
```

or individually:

```bash
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000   # backend + API docs at /docs
npm run dev --prefix customer-app                                     # customer app on http://localhost:3000
npm run dev --prefix ops-app                                          # ops app on http://localhost:3001
python -m pytest -q                                                   # 136 tests
python check_practice.py http://localhost:8000                        # judges' practice check
node customer-app/scripts/verify.mjs                                  # customer-app end-to-end checks
node ops-app/scripts/verify-ops.mjs                                   # ops-app end-to-end checks
```

## Test results (latest run)

```
Backend:          155 passed, 0 failed  (36s)  — incl. 27 engine + 19 SLA tests
Practice checker: 7/7 claims match + SLA smoke (3 actions) (isolated DB)
Customer app:     ALL CHECKS PASSED     (customer-app/scripts/verify.mjs)
Ops app:          ALL CHECKS PASSED     (ops-app/scripts/verify-ops.mjs)
Production build: vite build clean (both frontends)
```

Backend coverage now also includes: every engine rule R1–R8, precedence
(first match wins across rule combinations), exact threshold boundaries
(EARLY 15d, LATE 7d, DUPLICATE ±3d, TOTAL_LOSS 75%, HIGH_VALUE ₹100000,
fast-track ₹25000, NCB payout<stake strict), vehicle-age month counting,
the full metal depreciation band edges, zero-dep exhaustion after exactly 2
approved in-year claims, per-line vs final rounding, IDV cap / negative
floor, B1 missing-document sets per claim type, B4 notification sets per
outcome, the re-evaluation policy (status moves vs refresh-only vs frozen
human decisions), outbox persistence, and seed approved amounts reproduced
from the database (no hard-coded expectations).

Backend coverage includes: seeding/reset exactness, restart persistence, queue
priority order (pinned clock), S3 48h boundary, search/filter/sort/paging,
claim detail, status matrix (allowed + disallowed + automated-blocked), stale
409, rejection reason, document submission + auto-move to review, note
privacy, estimate updates, terminal blocking, tracking privacy + ownership
checks, and the end-to-end loop: customer files → appears in ops queue →
ops updates → customer sees it in tracking.

Customer-app verification (`node customer-app/scripts/verify.mjs`) files real
claims through the same payload builder the wizard UI uses:
- meta-driven data (claim types, per-type documents incl. theft = FIR +
  BOTH_KEYS, part types), 11 garages with network flags
- messy registration (`ka-03- lm-4321`) normalizes and looks up MP-1006;
  wrong registration → 400, unknown policy → 404
- complete accident claim → FAST_TRACK_APPROVED via engine rule R7 (payout
  6750 shown in the filing response and on tracking)
- incomplete-doc claim with estimate skipped → DOCS_PENDING, missing exactly
  DRIVING_LICENCE + REPAIR_ESTIMATE, provisional payout kept private
- theft claim without estimate → DOCS_PENDING, missing exactly
  DRIVING_LICENCE + BOTH_KEYS (no repair estimate requested)
- filing with wrong registration / unknown policy → friendly 422
- IST "today" = 2026-12-12 (scenario date); future dates blocked, today allowed
- **tracking**: valid lookup returns backend status_message/next_steps, meta-
  matching checklist, exactly-one real timeline event, estimate total 12000,
  settled amount null; unknown claim → 404 and wrong policy → 403 with the UI
  mapping both to one friendly message (asserted in component source);
  private ops note provably ABSENT from the tracking response while a
  customer-shared note appears in the timeline; document submission rejects
  unknown doc (422), missing policy_no (422), wrong policy (403); completing
  the checklist re-triages to CUSTOMER_CONFIRMATION_PENDING (engine rule R6:
  zero payout < NCB at stake) and the refreshed tracking shows both NCB
  advisory figures; theft tracking asks FIR + BOTH_KEYS and hides zero amounts
- **ops workflow** (files claims via the customer app's own payload builder,
  then drives them through the ops API): newly filed claims appear in the
  queue (search, filters, sorts verified; default order = backend attention
  order); detail shows policy/vehicle/declarations/estimate/audit plus the
  persisted engine decision (rule, breakdown, outbox); estimate replacement
  re-triages FAST_TRACK_APPROVED → SENIOR_REVIEW (rule R4, total-loss flags);
  document completion re-triages DOCS_PENDING → FAST_TRACK_APPROVED (R7);
  DOCS_PENDING → MANUAL_REVIEW with
  `expected_status` succeeds; stale `expected_status` → 409; automated
  status as target → 422; rejection without reason → 422, with reason →
  REJECTED; terminal claim blocks status + notes + estimate with 409;
  private note absent from customer tracking while shared note appears;
  status change (→ SENIOR_REVIEW) reaches customer tracking with backend
  wording; estimate replacement reflected in detail; source-level checks:
  `expected_status` always sent, transitions/terminal read from `/api/meta`,
  no SLA threshold hard-coded, note visibility labels present
- database reset to the 13 seed claims afterwards

## Remaining frontend work (next sessions)

1. README with architecture diagram — done (root README.md); product note and
   decision-log entries remain for submission.

## Pending for Level 3 (not started, by design)

- Anything beyond the Level 2 scope (no external AI calls per instructions) —
  Level 2 is complete: engine, integration, notifications and SLA job.

## Known limitations

- No authentication (actor is self-declared; fine for the demo, note in viva)
- No real file uploads (document checklist by design)
- Seed claims keep their recorded outcomes exactly as supplied (flags/rule
  fields null — the engine never rewrites history); new claims and
  re-evaluation triggers get full Level 2 decisions
- The SLA scheduler is off by default (deliberate: the official checker and
  tests reset the database; enable with `CLAIMDESK_SCHEDULER=on`); on-demand
  `run-sla` is always available and is what the judges' script uses
- SQLite single-writer: adequate for the buildathon scale
- Ops app: no explicit SLA/overdue indicator exists in the queue API, so the
  queue displays time-in-status (from `hours_in_status`) and preserves the
  backend's attention ordering instead of computing "overdue" itself — the
  48h threshold stays backend-only
- Ops app: the queue's flag filter is a text input (comma-separated, matching
  the API contract) plus chips derived from loaded rows, because `/api/meta`
  does not enumerate flag names; seed data has no flags until Level 2 runs
- Ops app: document submission on behalf of customers is not offered — the
  checklist API is the customer flow; ops has notes/status/estimate instead
- Customer app: CUSTOMER_CONFIRMATION_PENDING has no self-service action — the
  backend exposes no customer confirmation endpoint, so the tracking page
  shows an explanatory notice ("your claims team will contact you") instead
  of a button that would call an API that does not exist. If a confirmation
  endpoint is added (Level 2 R6), only `TrackClaim.jsx` changes.
- Customer app: tracking does not persist across refreshes (fresh search by
  design — the claim ID + policy number are the credentials)
- Customer app: responsive layout is mobile-first CSS but was not visually
  verified (CLI-only session); desktop design reviewed by the user in-browser
- Contract limitation (theft): `POST /api/claims` requires `garage_id` for
  every claim type, theft included (API.md body schema; practice claim PC-5
  supplies G-10 for a theft), and the claim's `garage_id` column is NOT NULL.
  The customer app therefore still asks theft customers to pick a service
  location (explained as "where the vehicle/claim will be handled"), rather
  than fabricating a value — repair estimates, by contrast, are genuinely
  optional, so theft skips them (`estimate: []`). If the contract later makes
  garage optional for theft, only `StepGarage.jsx` and `payload.js` change.
