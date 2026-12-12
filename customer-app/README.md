# ClaimDesk — Customer app (port 3000)

React + Vite app for policyholders:

- **File a claim** — a guided wizard (claim type → policy verification →
  incident → garage & estimate → documents → review) that can be submitted
  even with documents missing; the success screen shows the claim ID, status,
  what's still needed and next steps, with a **Track this claim** shortcut.
- **Track a claim** — claim ID + policy number unlocks the customer-safe view:
  plain-language status and next steps (all statuses, including Level 2 ones,
  worded by the backend), the document checklist with submission of additional
  document identifiers, financial figures only when available, and the
  customer-visible history timeline. Unknown claim IDs and someone else's
  policy number get the same friendly message.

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

3. Open http://localhost:3000

## Configuration

The backend base URL comes from `VITE_API_URL` and defaults to
`http://localhost:8000`. To point somewhere else, copy `.env.example` to
`.env.local`, change the value, and restart the dev server.

## Notes

- Business rules (claim types, required documents per type, estimate part
  types, terminal statuses) are read from `GET /api/meta`; status messages and
  next steps come verbatim from the track endpoint — nothing is hard-coded
  here.
- The wizard state survives accidental refreshes (sessionStorage) and going
  back never loses entered information.
- Tracking enforces ownership via the policy number, exactly as the backend
  does; the UI shows one neutral error for both unknown claim and wrong
  policy so the screen can't be used to probe claim IDs.
- `npm run build` produces a production build in `dist/`.
- `node scripts/verify.mjs` (backend must be running) files real claims and
  exercises tracking end to end, including note privacy at the API level.
