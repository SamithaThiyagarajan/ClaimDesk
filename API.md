# ClaimDesk API Documentation

Base URL: `http://localhost:8000`

All request/response bodies are JSON. All timestamps are **IST without timezone
suffix** (`YYYY-MM-DDTHH:MM:SS`, e.g. `2026-12-12T18:00:00`). This document is
the contract for the two frontends (customer app :3000, ops app :3001).

Interactive docs: open `http://localhost:8000/docs` (Swagger UI) while the
backend runs.

## Error format

All errors return `{"detail": "<human-readable message>"}`.

| HTTP | Meaning |
|---|---|
| 404 | Claim / policy not found |
| 400 | Policy–registration mismatch on lookup |
| 403 | Claim does not belong to the supplied policy number (customer context) |
| 409 | Duplicate claim ID; terminal claim; stale `expected_status` (someone changed it first) |
| 422 | Validation error: unknown enum value, bad date/timestamp, disallowed transition, missing rejection reason, non-positive amount, missing parameter. Pydantic primitive-type errors return a list of objects instead of a string. |

## Status model

```
Filing (Level 2 engine decides at POST /api/claims):
  R1 policy inactive          -> REJECT_RECOMMENDED
  R2 exclusion                -> REJECT_RECOMMENDED
  R3 missing documents        -> DOCS_PENDING
  R4 theft / total loss / high value -> SENIOR_REVIEW
  R5 early / late / duplicate -> MANUAL_REVIEW
  R6 payout < NCB at stake    -> CUSTOMER_CONFIRMATION_PENDING
  R7 payout <= 25000 @ network garage -> FAST_TRACK_APPROVED
  R8 otherwise                -> MANUAL_REVIEW

Manual transition matrix (ops):
  DOCS_PENDING                   -> MANUAL_REVIEW
  MANUAL_REVIEW                  -> DOCS_PENDING | SENIOR_REVIEW | APPROVED | REJECTED
  SENIOR_REVIEW                  -> DOCS_PENDING | MANUAL_REVIEW | APPROVED | REJECTED
  REJECT_RECOMMENDED             -> REJECTED | MANUAL_REVIEW | SENIOR_REVIEW
  CUSTOMER_CONFIRMATION_PENDING  -> MANUAL_REVIEW | DOCS_PENDING
  FAST_TRACK_APPROVED            -> SETTLED
  APPROVED                       -> SETTLED

Automated (Level 2 engine only, never manually assignable):
  REJECT_RECOMMENDED, CUSTOMER_CONFIRMATION_PENDING, FAST_TRACK_APPROVED, AUTO_CLOSED

Terminal (no further modifications of any kind):
  SETTLED, REJECTED, AUTO_CLOSED
```

`status_updated_at` changes **only when the status changes** — notes and
estimate edits leave it untouched. The engine may move a claim only while it
sits in DOCS_PENDING / FAST_TRACK_APPROVED / CUSTOMER_CONFIRMATION_PENDING
(document or estimate changes); human-held review states keep their status
(fresh financials only); APPROVED and terminal claims are never re-evaluated.

---

## Customer flow endpoints

### `GET /api/policies/lookup?policy_no=MP-1001&reg_no=KA-01-AB-1234`

Identify the policy while filing (step 1 of the customer flow). Expired
policies are returned normally — activity is checked at triage (Level 2).

Request body: none (query parameters: `policy_no`, `reg_no`).

Response `200`:
```json
{
  "policy_no": "MP-1001",
  "holder_first_name": "Arjun",
  "city": "Bengaluru",
  "vehicle": {"make_model": "Hyundai i20", "reg_no": "KA-01-AB-1234", "first_registration_date": "2024-08-10"},
  "idv_inr": 650000,
  "start_date": "2026-08-10",
  "end_date": "2027-08-09",
  "zero_dep_addon": true,
  "ncb_percent": 20,
  "base_od_premium_inr": 14000
}
```
Errors: `404` unknown policy number, `400` registration does not match the policy.

### `GET /api/garages`

All garages with network membership (cashless only where `network: true`).
Request body: none.
Response `200`: `[{"garage_id": "G-01", "name": "Silk Board Motors", "city": "Bengaluru", "network": true}, ...]` (11 items).

### `POST /api/claims`

File a claim. Body = practice-claim schema (`data/practice_claims.json`);
`claim_id`, `reported_at`, `vehicle_reg_no` are optional.

```json
{
  "policy_no": "MP-1006",
  "claim_type": "accident",
  "incident_date": "2026-12-01",
  "reported_at": "2026-12-01T20:00:00",
  "garage_id": "G-01",
  "description": "Reversed into a pole; rear bumper cracked.",
  "declarations": {"driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false, "cause": "collision"},
  "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
  "estimate": [{"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000}],
  "vehicle_reg_no": "KA-03-LM-4321"
}
```

Enums: claim types `accident | theft | flood | glass`; documents
`RC | DRIVING_LICENCE | REPAIR_ESTIMATE | PHOTOS | FIR | BOTH_KEYS`; part
types `plastic | rubber | fibreglass | glass | paint | labour | metal | total`.
Empty `documents_submitted`/`estimate` allowed. `reported_at` is generated
from the server clock (IST) when omitted. `vehicle_reg_no` is verified against
the policy when supplied; practice requests omit it.

Response `200` (exact contract — do not change; values are the engine's
decision for the filed claim):
```json
{"claim_id": "CL-0117", "status": "FAST_TRACK_APPROVED", "flags": [], "estimated_payable_inr": 6750, "missing_documents": [], "notifications": ["ACK", "APPROVED"]}
```
- `status`/`flags`/`estimated_payable_inr`/`missing_documents` come from the
  deterministic triage engine (rules Parts A & B) run in the same transaction.
- `notifications` lists the queued outbox templates (B4): always `"ACK"` on a
  new claim, plus `"DOCS_MISSING"` (R3), `"APPROVED"` (R7) or `"NCB_ADVISORY"`
  (R6) when the engine lands the claim in one of those statuses.
  REJECT_RECOMMENDED / review statuses queue **nothing** — rejections are
  never communicated automatically.
Errors: `409` supplied `claim_id` already exists; `422` validation errors.

### `GET /api/claims/{claim_id}/track?policy_no=MP-1006`

Customer tracking. The `policy_no` must match the claim (ownership check).

Request body: none (`policy_no` is a required query parameter).

Response `200`:
```json
{
  "claim_id": "CL-0111",
  "claim_type": "accident",
  "status": "DOCS_PENDING",
  "status_message": "We need a few documents from you before we can review your claim.",
  "next_steps": ["Check the missing documents list below.", "Share them with our team or hand them to your garage.", "Your review starts as soon as the checklist is complete."],
  "incident_date": "2026-11-20",
  "reported_at": "2026-12-08T10:00:00",
  "status_updated_at": "2026-12-08T10:00:00",
  "policy": {"policy_no": "MP-1010", "vehicle": {"make_model": "Toyota Innova Crysta", "reg_no": "KA-05-UV-5566"}},
  "garage": {"name": "Silk Board Motors", "city": "Bengaluru", "network": true},
  "documents": {"required": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"], "submitted": ["RC", "PHOTOS"], "missing": ["DRIVING_LICENCE", "REPAIR_ESTIMATE"]},
  "estimate_total_inr": 17500,
  "settled_amount_inr": null,
  "estimated_payable_inr": null,
  "ncb_at_stake_inr": null,
  "timeline": [
    {"timestamp": "2026-12-12T13:10:46", "from_status": null, "to_status": "DOCS_PENDING", "text": "Claim filed as 'accident' ..."}
  ]
}
```

Notes for the frontend:
- `status_message` is a ready-to-display sentence per status; render it as the
  headline. `next_steps` is the action list under it.
- `timeline` contains only customer-visible events (private ops notes and the
  internal TRIAGE records are excluded server-side). Seed claims have empty
  timelines — never invent history.
- `settled_amount_inr` is non-null only after approval/settlement.
- Level 2, customer-safe: `estimated_payable_inr` is non-null only where the
  rules tell the customer the amount (FAST_TRACK_APPROVED,
  CUSTOMER_CONFIRMATION_PENDING; the latter also carries `ncb_at_stake_inr`).
  Provisional DOCS_PENDING payouts, flags, the matched rule and the financial
  breakdown are internal and never appear here.
- Errors: `403` wrong policy, `404` unknown claim, `422` missing `policy_no`.

### `POST /api/claims/{claim_id}/documents`

Submit additional documents (checklist names only, no file upload). Customers
must include their `policy_no`; ops may omit it.

Request: `{"documents": ["DRIVING_LICENCE"], "actor": "customer", "policy_no": "MP-1010"}`
Response `200`:
```json
{"claim_id": "CL-0111", "documents_submitted": ["RC", "PHOTOS", "DRIVING_LICENCE"], "missing_documents": ["REPAIR_ESTIMATE"], "status": "DOCS_PENDING"}
```
When the checklist becomes complete on a `DOCS_PENDING` claim, the triage
engine re-evaluates it and the response's `status` reflects the new rule
outcome (e.g. FAST_TRACK_APPROVED via R7, MANUAL_REVIEW via R5). Duplicates
are ignored. Errors: `403` wrong policy, `409` terminal claim, `422` unknown
document / customer without `policy_no`.

---

## Ops flow endpoints

### `GET /api/claims` — the ops queue

Request body: none (filtering, sorting and paging via the query parameters
below).

Query parameters:

| Param | Values | Default |
|---|---|---|
| `q` | free text; searches claim ID or policy number (case-insensitive contains) | — |
| `status` | any status (see status model) | — |
| `claim_type` | `accident \| theft \| flood \| glass` | — |
| `flags` | comma-separated flag names; claim matches if it has ANY | — |
| `sort` | `attention` \| `newest` \| `oldest` | `attention` |
| `limit` / `offset` | paging, limit ≤ 500 | 200 / 0 |

Default `attention` order groups claims by what ops must do next (using the
organizer's SLA threshold from rules B5/S3), longest time in the current status
first within each group:

| Priority | Group | Statuses |
|---|---|---|
| 0 | Overdue review decisions | MANUAL_REVIEW / SENIOR_REVIEW in status **more than 48h** (S3 breach) |
| 1 | Other review decisions | MANUAL_REVIEW / SENIOR_REVIEW within 48h, plus REJECT_RECOMMENDED (needs a human decision) |
| 2 | Settlement tasks | FAST_TRACK_APPROVED / APPROVED awaiting settlement |
| 3 | Customer-dependent | DOCS_PENDING / CUSTOMER_CONFIRMATION_PENDING |
| 4 | Terminal | SETTLED / REJECTED / AUTO_CLOSED |

`newest`/`oldest` sort by `reported_at`.

Response `200`:
```json
{
  "items": [
    {
      "claim_id": "CL-0104", "policy_no": "MP-1006", "holder_first_name": "Neha",
      "claim_type": "glass", "status": "FAST_TRACK_APPROVED", "flags": [],
      "incident_date": "2026-10-14", "reported_at": "2026-10-14T08:30:00",
      "status_updated_at": "2026-10-14T08:31:00",
      "garage_id": "G-01", "garage_name": "Silk Board Motors", "garage_network": true,
      "missing_documents_count": 0, "estimate_total_inr": 11000, "hours_in_status": 1420.7
    }
  ],
  "total": 13
}
```

### `GET /api/claims/{claim_id}` — ops claim detail

Everything on one screen: claim, policy + vehicle, garage, declarations,
documents, estimate, flags, SLA state, the engine's triage decision and the
full audit history.

Request body: none.

Response `200` (abridged):
```json
{
  "claim_id": "CL-0117", "claim_type": "accident", "status": "FAST_TRACK_APPROVED",
  "status_updated_at": "2026-12-12T13:10:46",
  "incident_date": "2026-12-01", "reported_at": "2026-12-01T20:00:00",
  "description": "Reversed into a pole; rear bumper cracked.",
  "declarations": {"driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false, "cause": "collision"},
  "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
  "missing_documents": [], "flags": [],
  "estimated_payable_inr": 6750, "approved_amount_inr": null,
  "matched_rule_id": "R7",
  "decision_reason": "Estimated payout ₹6,750 is within the fast-track limit and the garage is in network.",
  "decision_breakdown": {"car_age_months": 88, "deductible_inr": 1000, "lines": [{"item": "Rear bumper", "depreciation_percent": 50, "after_depreciation_inr": 3500}], "total_after_depreciation_inr": 7750, "ncb_at_stake_inr": 4000},
  "reminders_sent": 0, "last_reminder_at": null,
  "notifications": [{"template": "ACK", "recipient": "customer", "created_at": "2026-12-12T13:10:46", "payload": {}},
                    {"template": "APPROVED", "recipient": "customer", "created_at": "2026-12-12T13:10:46", "payload": {"estimated_payable_inr": 6750}}],
  "policy": {"policy_no": "MP-1006", "holder_first_name": "Neha", "city": "Bengaluru",
             "vehicle": {"make_model": "Maruti Swift", "reg_no": "KA-03-LM-4321", "first_registration_date": "2019-07-01"},
             "idv_inr": 380000, "start_date": "2026-07-01", "end_date": "2027-06-30",
             "zero_dep_addon": false, "ncb_percent": 50, "base_od_premium_inr": 8000},
  "garage": {"garage_id": "G-01", "name": "Silk Board Motors", "city": "Bengaluru", "network": true},
  "estimate": [{"position": 0, "item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000}],
  "estimate_total_inr": 12000,
  "history": [{"timestamp": "...", "actor": "customer", "event_type": "CLAIM_CREATED",
               "from_status": null, "to_status": "FAST_TRACK_APPROVED", "text": "Claim filed ...",
               "visible_to_customer": true}]
}
```

Notes for the frontend:
- `matched_rule_id` / `decision_reason` / `decision_breakdown` are the
  persisted engine decision (null for seed claims — they are never
  re-evaluated). Render the breakdown for explainability.
- `notifications` is the B4 outbox for this claim (recorded, not sent).
- `history` includes internal `TRIAGE` events with
  `visible_to_customer: false` — badge them "Internal only" like private notes.

### `PATCH /api/claims/{claim_id}/status`

Controlled transition with optimistic locking.

Request:
```json
{"to_status": "APPROVED", "expected_status": "MANUAL_REVIEW", "reason": "Verified with garage.", "actor": "ops"}
```
Rules: `expected_status` must equal the claim's current status (else `409` —
someone moved it first; re-fetch and retry). `reason` is mandatory (non-empty)
for `REJECTED` and is recorded in the audit trail. Automated statuses are
rejected with `422`. Terminal claims are blocked with `409`.

Response `200`: `{"claim_id": "CL-0115", "previous_status": "MANUAL_REVIEW", "status": "APPROVED", "status_updated_at": "2026-12-12T13:10:45"}`

### `POST /api/claims/{claim_id}/notes`

Ops note. **Private by default** — set `visible_to_customer: true` to show it
on the customer's timeline.

Request: `{"text": "Suspect inflated estimate — verify with garage.", "actor": "ops", "visible_to_customer": false}`
Response `200`: `{"claim_id": "CL-0115", "note": {"timestamp": "...", "actor": "ops", "event_type": "NOTE", "from_status": null, "to_status": null, "text": "...", "visible_to_customer": false}}`

### `PUT /api/claims/{claim_id}/estimate`

Replace the whole estimate (checklist data, not file storage). Same line schema
as filing; part types validated; amounts ≥ 0. The triage engine re-evaluates
afterwards: automation-owned statuses (DOCS_PENDING, FAST_TRACK_APPROVED,
CUSTOMER_CONFIRMATION_PENDING) may move to the new rule outcome; human-held
review states keep their status but get fresh financials; APPROVED/terminal
claims are never re-evaluated (terminal → 409 as before).

Request: `{"estimate": [{"item": "Bonnet", "part_type": "metal", "amount_inr": 14000}], "actor": "ops"}`
Response `200`: `{"claim_id": "CL-0115", "status": "SENIOR_REVIEW", "estimate": [{"position": 0, "item": "Bonnet", "part_type": "metal", "amount_inr": 14000}], "estimate_total_inr": 14000}`
(`status` is the post-re-evaluation status; it may differ from the status
before the edit.)

---

## Metadata for both frontends

### `GET /api/meta`

The business vocabularies both apps need — **frontends must not hard-code
these**; render dropdowns and checklists from this endpoint so rules live only
in the backend.

Request body: none.

Response `200`:
```json
{
  "claim_types": ["accident", "theft", "flood", "glass"],
  "required_documents": {
    "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"]
  },
  "document_names": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS", "FIR", "BOTH_KEYS"],
  "part_types": ["plastic", "rubber", "fibreglass", "glass", "paint", "labour", "metal", "total"],
  "statuses": ["SETTLED", "FAST_TRACK_APPROVED", "REJECTED", "DOCS_PENDING", "MANUAL_REVIEW", "SENIOR_REVIEW", "REJECT_RECOMMENDED", "APPROVED", "CUSTOMER_CONFIRMATION_PENDING", "AUTO_CLOSED"],
  "terminal_statuses": ["SETTLED", "REJECTED", "AUTO_CLOSED"],
  "automated_statuses": ["FAST_TRACK_APPROVED", "REJECT_RECOMMENDED", "CUSTOMER_CONFIRMATION_PENDING", "AUTO_CLOSED"],
  "status_transitions": {"DOCS_PENDING": ["MANUAL_REVIEW"], "MANUAL_REVIEW": ["APPROVED", "DOCS_PENDING", "REJECTED", "SENIOR_REVIEW"], "SETTLED": []}
}
```
`status_transitions` covers every status; terminal and automated-only statuses
have empty or absent manual targets — disable those buttons in the ops UI.

---

## Admin & judges' contract (unchanged from Level 2 spec)

### `POST /api/admin/reset` — body `{}`

Resets the database to exactly the seed data; clears generated claims, audit
events, notes and notifications. Transactional.
Response `200`: `{"ok": true, "counts": {"policies": 12, "garages": 11, "claims": 13, "estimate_lines": 36}}`

### `POST /api/admin/run-sla`

Runs the SLA job (rules B5) once, as of the supplied `now`. The same service
the optional background scheduler uses; the two are serialized and can never
overlap. Every timestamp the job writes (`last_reminder_at`,
`status_updated_at`, notification `created_at`, audit timestamps) is the
supplied `now` — the call is fully deterministic.

Request: `{"now": "2026-12-12T18:00:00"}` — `now` is required and must be an
IST timestamp without timezone suffix. Malformed values (or a timezone
suffix) → `422` with a friendly detail.

Response `200` (exact contract — only claims that got an action **this run**):
```json
{"actions": [{"claim_id": "CL-0111", "action": "REMINDER_SENT"},
             {"claim_id": "CL-0113", "action": "AUTO_CLOSED"},
             {"claim_id": "CL-0115", "action": "SLA_BREACH"}]}
```

Rules applied (per claim, in claim_id order, at most one action per claim per
run):

| # | Condition | Action | Side effects |
|---|---|---|---|
| S1 | DOCS_PENDING, fewer than 3 reminders sent, ≥ 72h since the last reminder (or since `status_updated_at` if none) | `REMINDER_SENT` | `reminders_sent` += 1, `last_reminder_at` = now, REMINDER outbox (customer), customer-visible audit event. `status_updated_at` untouched. |
| S2 | DOCS_PENDING, 3 reminders already sent, ≥ 15 days since `status_updated_at` | `AUTO_CLOSED` | status → AUTO_CLOSED (terminal), `status_updated_at` = now, AUTO_CLOSED outbox (customer), customer-visible audit event |
| S3 | MANUAL_REVIEW or SENIOR_REVIEW, **more than** 48h since `status_updated_at` | `SLA_BREACH` | SLA_BREACH outbox (**ops lead only**), internal audit event (`visible_to_customer=false`, never on the customer timeline) |

Idempotency: repeating the same request generates no duplicate actions —
S1's clock moves with each reminder, S2/S3 only apply while the claim sits in
the triggering status, and S3 is deduplicated **per status stay** (no new
breach notification while none exists with `created_at >= status_updated_at`;
ops moving the claim to another review status starts a new stay and a fresh
breach may fire — implementation decision, the contract is silent on repeats).

`POST /api/admin/reset` clears every generated notification, audit event and
SLA state, restoring the seed's original reminder counts and timestamps.

---

## Audit events (internal model, surfaced via `history` / `timeline`)

Every modification writes an `audit_events` row in the same transaction as the
change: `id, claim_id, timestamp, actor, event_type, from_status, to_status,
text, visible_to_customer`. Event types: `CLAIM_CREATED`, `TRIAGE` (Level 2
engine decision record, actor `engine`, always internal),
`STATUS_CHANGED` (human, engine and SLA auto-close moves), `DOCUMENTS_SUBMITTED`,
`NOTE`, `ESTIMATE_UPDATED`, `REMINDER_SENT` (SLA, customer-visible),
`SLA_BREACH` (SLA, always internal). Seed claims carry **no** invented
history — rows exist only for actions that actually happened.
