# ClaimDesk — Customer app (port 3000)

React + Vite app for policyholders: a guided claim-filing wizard (claim type →
policy verification → incident → garage & estimate → documents → review) with
a success screen showing the claim ID, status, missing documents and next
steps. Claim tracking is a planned follow-up; the landing page links to a
placeholder for it.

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
  types) are read from `GET /api/meta` — nothing is hard-coded here.
- The wizard state survives accidental refreshes (sessionStorage) and going
  back never loses entered information.
- `npm run build` produces a production build in `dist/`.
