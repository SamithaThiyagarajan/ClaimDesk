# ClaimDesk — Project Status

Updated: 12 Dec 2026 (Stage C complete, backend feature-complete for Level 1).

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
  documents + estimate + flags + complete audit history
- Controlled status transitions (matrix in `backend/app/constants.py`), optimistic
  locking via `expected_status` (409 on stale), mandatory rejection reason,
  automated statuses not manually assignable, terminal states fully blocked
- Document checklist submission (customer requests verified against the claim's
  policy); completing the checklist moves DOCS_PENDING → MANUAL_REVIEW (provisional)
- Ops notes (private by default, explicit customer sharing) and estimate replacement
- Customer tracking `GET /api/claims/{id}/track?policy_no=`: ownership check,
  customer-safe fields only, per-status plain-language messages and next steps,
  customer-visible timeline only, no invented history for seed claims
- `GET /api/meta`: claim types, required documents, document names, part types,
  statuses, transition matrix — frontends never hard-code business rules
- Clock changed to real current IST time (demo-realistic timestamps)

## Architecture

```
customer app (React:3000, later)  ─┐
ops app (React:3001, later)       ─┼─> FastAPI backend (:8000) ─> SQLite (backend/claimdesk.db)
check_practice.py (judges)        ─┘         │
                                       routes -> services -> models (modular monolith)
                                       audit_events: append-only, written in the
                                       same transaction as every change
```

- Backend package: `backend/app/` — `config.py`, `clock.py`, `constants.py`
  (every business enum + transition matrix + SLA threshold, each with its
  source citation), `database.py`, `models/`, `schemas/`, `services/`, `routes/`.
- API contract for frontends: **`API.md`** (use this when building the UIs).
- Judge contract unchanged: `POST /api/claims` returns exactly
  `{claim_id, status, flags, estimated_payable_inr, missing_documents, notifications}`.

## How to run

```bash
pip install -r requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000   # backend + API docs at /docs
python -m pytest -q                                                   # 100 tests
python check_practice.py http://localhost:8000                        # judges' practice check
```

## Test results (latest run)

```
100 passed, 0 failed  (25s)
```
Coverage includes: seeding/reset exactness, restart persistence, queue priority
order (pinned clock), S3 48h boundary, search/filter/sort/paging, claim detail,
status matrix (allowed + disallowed + automated-blocked), stale 409, rejection
reason, document submission + auto-move to review, note privacy, estimate
updates, terminal blocking, tracking privacy + ownership checks, and the
end-to-end loop: customer files → appears in ops queue → ops updates →
customer sees it in tracking.

## Remaining frontend work (next sessions)

1. Customer app (:3000): policy lookup → claim-type-first filing wizard (per
   product direction; checklists from `/api/meta`) → tracking page (status
   message, next steps, document submission, timeline) — mobile-first.
2. Ops app (:3001): queue with priority groups + filters → claim detail with
   status actions (disable disallowed transitions via `/api/meta`), notes,
   estimate editor, audit history.
3. README with architecture diagram; product note; decision-log entries.

## Pending for Level 2 (not started, by design)

- Triage engine (rules R1–R8, first match wins) replacing provisional statuses
- Payout estimate (M-2/M-4/M-5 depreciation, zero-dep 2-claim limit, deductible, IDV cap)
- Flags B2 (EARLY_CLAIM, LATE_INTIMATION, DUPLICATE_SUSPECTED, TOTAL_LOSS_CANDIDATE,
  HIGH_VALUE, ZERO_DEP_EXHAUSTED, NCB_ADVISORY)
- Notifications outbox writes (B4) — table exists, nothing writes it yet
- SLA job S1–S3 + `POST /api/admin/run-sla` endpoint (S3's 48h threshold is
  already used by the queue priority)
- Customer NCB confirmation flow (R6)
- Automated re-evaluation replacing the provisional document-completion rule

## Known limitations

- No authentication (actor is self-declared; fine for the demo, note in viva)
- No real file uploads (document checklist by design)
- `flags`/`estimated_payable_inr` are Level 2 fields: present, null/empty until then
- SQLite single-writer: adequate for the buildathon scale
