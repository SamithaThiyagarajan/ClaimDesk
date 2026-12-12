# ClaimDesk — car-insurance claims, from first click to ops desk

Buildathon project (ACKO AI-led, 12 Dec 2026). Two independent frontends over
one shared FastAPI backend and SQLite database. Everything in the data files
is synthetic.

| App | Who | URL |
|---|---|---|
| Customer app | policyholder filing and tracking a claim | http://localhost:3000 |
| Ops app | claims team working the queue | http://localhost:3001 |
| Backend | both apps + the judges' check script | http://localhost:8000 (API docs at `/docs`) |

**API documentation:** [`API.md`](API.md) — every implemented endpoint with its
method, path, purpose, request body, response and example.
Base URL: `http://localhost:8000`.

## Run it (3 commands)

One-time setup:

```
pip install -r requirements.txt
npm install --prefix customer-app
npm install --prefix ops-app
```

Then start all three apps (Windows):

```
start-all.cmd
```

or the three commands it wraps (any OS):

```
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
npm run dev --prefix customer-app
npm run dev --prefix ops-app
```

A claim filed in the customer app appears in the ops queue immediately — both
frontends talk to the same backend on port 8000. The database
(`backend/claimdesk.db`) is seeded from `data/seed_claims.json` on first
startup; `POST /api/admin/reset` returns it to exactly the seed state.

### Optional: background SLA scheduler

The SLA job (missing-document reminders, auto-close, breach detection — rules
B5) always runs **on demand** via `POST /api/admin/run-sla` (the judges'
script uses this). To additionally run it periodically in the background:

```
set CLAIMDESK_SCHEDULER=on            # enable (default: off)
set CLAIMDESK_SCHEDULER_MINUTES=15    # interval, minimum 5 (default: 15)
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Scheduling is **off by default** on purpose: tests and the official checker
reset the database and drive the SLA job on demand, and a background job must
never mutate claim state underneath them. When enabled, the first background
run happens after one full interval (never immediately at startup), uses the
same serialized SLA service as the endpoint (the two can never overlap), and
timestamps everything with the centralized IST clock.

## Architecture

```
customer app (React :3000)  ─┐
ops app (React :3001)        ┼─> FastAPI backend (:8000) ─> SQLite (backend/claimdesk.db)
check_practice.py (judges)  ─┘         │
                                   routes -> services -> models
                                   engine/ (pure triage rules) +
                                   sla_service + scheduler (rules B5)
                                   audit_events: append-only, written in the
                                   same transaction as every change
```

- `backend/app/` — FastAPI modular monolith (routes → services → models).
- `customer-app/` — guided claim filing wizard + customer tracking.
- `ops-app/` — claims queue (backend priority order) + claim detail with
  status actions, notes and estimate editing.
- `API.md` — the API contract both frontends consume.
- `PROJECT_STATUS.md` — what is built, verified and still open.

## What's done, what isn't

**Level 3 option chosen: Not attempted** — this submission is Levels 1 + 2
(per the brief: "a polished Level 1 plus a correct Level 2 beats a rushed
attempt at all three levels").

- [x] Level 1 — customer filing + tracking, ops desk, shared backend and database
- [x] Level 2 — deterministic triage engine, payout calculator, notification
      outbox, SLA job (`python check_practice.py http://localhost:8000` →
      **7/7** practice cases match)
- [ ] Level 3 — not implemented

## Development evidence

- `DECISION_LOG.md` — the product and technical choices behind ClaimDesk, each
  tied to the verified moment it was first recorded (compiled retrospectively
  from the session exports below and Git history).
- `RESEARCH_LOG.md` — findings from the problem statement, rules & API
  contract, datasets and practice checker, each with its source and the
  implementation it drove.
- Git history — eight incremental commits (12:59–17:13, 12 Dec 2026), one per
  reviewed stage.
- **OpenCode session exports** — all five unedited development transcripts.
  They are preserved locally and git-ignored
  (`.gitignore` rule `data/session*.json`), and are available for separate
  submission to the evaluators:

| File | Size (bytes) | Valid JSON |
|---|---|---|
| `data/session.json` | 1,122,256 | yes |
| `data/session-backend-complete.json` | 3,557,834 | yes |
| `data/session-level1-complete.json` | 3,050,842 | yes |
| `data/session-level2-complete.json` | 3,640,774 | yes |
| `data/session-final-submission.json` | 3,943,556 | yes |

Sizes and JSON validity verified 12 Dec 2026.
