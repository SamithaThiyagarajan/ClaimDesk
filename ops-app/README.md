# ClaimDesk — Ops app (port 3001)

React + Vite dashboard for the claims team: a prioritized claims queue and a
single-screen claim detail with the actions the API contract supports.

## Run it

1. Start the backend first (from the repo root):

   ```
   python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```

2. Then, in this folder:

   ```
   npm install
   npm run dev
   ```

3. Open http://localhost:3001 — or use the root `start-all.cmd` to launch all
   three apps at once.

## Configuration

The backend base URL comes from `VITE_API_URL` and defaults to
`http://localhost:8000`. To point somewhere else, copy `.env.example` to
`.env.local`, change the value, and restart the dev server.

## What it does

- **Queue** — backend default `attention` ordering (overdue reviews first,
  then reviews, settlements, customer-dependent, terminal), search by claim
  ID / policy number, status / type / flag filters, three sort orders,
  pagination and a manual refresh. Time-in-status comes from the API
  (`hours_in_status`); no SLA threshold is hard-coded.
- **Claim detail** — policy + vehicle, incident + declarations, garage,
  documents (submitted / missing), estimate breakdown with editing, risk
  flags (empty until Level 2), Level 2 financial fields shown only when the
  backend has calculated them, and the full audit history with
  "Internal only" / "Visible to customer" labels.
- **Actions** — status transitions read live from `GET /api/meta`
  (`status_transitions`); every update sends the on-screen status as
  `expected_status` (optimistic locking). A 409 means someone changed the
  claim first — the UI explains this and refreshes the detail. Rejection
  requires a reason. Notes are private by default with an explicit
  "Visible to customer" option. Terminal claims (from `terminal_statuses`)
  offer no mutations at all.
- `node scripts/verify-ops.mjs` (backend must be running) exercises the whole
  workflow end to end, including note privacy as seen from customer tracking.
