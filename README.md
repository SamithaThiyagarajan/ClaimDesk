# ClaimDesk — car-insurance claims, from first click to ops desk

Buildathon project (ACKO AI-led, 12 Dec 2026). Two independent frontends over
one shared FastAPI backend and SQLite database. Everything in the data files
is synthetic.

| App | Who | URL |
|---|---|---|
| Customer app | policyholder filing and tracking a claim | http://localhost:3000 |
| Ops app | claims team working the queue | http://localhost:3001 |
| Backend | both apps + the judges' check script | http://localhost:8000 (API docs at `/docs`) |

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

## Architecture

```
customer app (React :3000)  ─┐
ops app (React :3001)        ┼─> FastAPI backend (:8000) ─> SQLite (backend/claimdesk.db)
check_practice.py (judges)  ─┘         │
                                   routes -> services -> models
                                   audit_events: append-only, written in the
                                   same transaction as every change
```

- `backend/app/` — FastAPI modular monolith (routes → services → models).
- `customer-app/` — guided claim filing wizard + customer tracking.
- `ops-app/` — claims queue (backend priority order) + claim detail with
  status actions, notes and estimate editing.
- `API.md` — the API contract both frontends consume.
- `PROJECT_STATUS.md` — what is built, verified and still open.
