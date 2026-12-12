# Research Log

Running notes on requirements research for ClaimDesk (ACKO AI-led Buildathon, 12 Dec 2026).

**Sources of truth:** `1-Problem-Statement.pdf` (7 pages), `2-Rules-and-API-Contract.pdf`
(5 pages: Part A policy rules M-1…M-9, Part B ops playbook B1…B5, Part C API contract),
`data/seed_claims.json`, `data/policies.json`, `data/garages.json`,
`data/practice_claims.json`, `data/practice_expected.json`, `check_practice.py`.
Text was extracted with `pypdf` and read in full before implementation began.
Each finding below lists its source and how it shaped ClaimDesk.

## Problem statement (`1-Problem-Statement.pdf`)

- **Three levels, weighted 50/30/20; "a level only counts if the level below it
  works"** (§2, level table). → Drove the staged build order: complete, commit and
  regression-test each stage before starting the next (7 commits, 12:59–16:44).
- **"Use AI's help, not AI's brain… every decision must be yours, and you must be
  able to explain and defend it"** (§2). → A decision-log template was created at
  12:35; its entries were compiled retrospectively from the retained session
  exports and Git history (see `DECISION_LOG.md`).
- **"Level 2 is plain code. The rules engine shouldn't call an LLM at all. That
  makes it cheaper, faster, testable and correct"** (§2, AI notes). → The triage
  engine is a pure function with no AI calls and no database access; AI usage was
  reserved for development tooling, not the product.
- **"The judges have hidden claims and scenarios that you won't see"** (§4). → No
  practice claim IDs or expected outputs are hard-coded anywhere; tests derive
  expectations from the rules text and seed data.
- **Deliverable naming and the practice checker** (§1 file table, §4): judges run
  `check_practice.py http://localhost:8000`; README must explain startup in
  ≤ 3 commands. → `start-all.cmd` (3 commands), checker file left unmodified.
- The AI gateway (`lpu-hack.ackodev.com/openai`, key in an environment variable) is
  a Level 3 concern; noted and deliberately unused in Levels 1–2.

## Rules and API contract (`2-Rules-and-API-Contract.pdf`)

- **Part A (M-1…M-9)**: covered event types; IDV as the annual cap (M-2); ₹1,000
  compulsory deductible on every claim (M-3); per-line depreciation — plastic/rubber
  50%, fibreglass 30%, glass 0%, paint 25%, labour 0%, and metal by vehicle age in
  *full months* (month counts only when its day is reached), bands 0/5/10/15/25/35/40%
  (M-4); zero-dep add-on suppresses depreciation but is exhausted after 2 approved
  claims in the policy year (M-5); exclusions — no valid licence, alcohol, commercial
  use, mechanical/electrical breakdown, wear and tear (M-6); incident date must fall
  inside `start_date`–`end_date` (M-7, bounds inclusive); cashless only at
  `network: true` garages (M-8); NCB at stake = NCB% × base OD premium (M-9).
  → Every threshold lives in `backend/app/constants.py` with its rule citation; the
  metal "full months" wording was the subtlest reading and has boundary tests.
- **Part B (B1…B5)**: required documents per claim type (B1 — theft wants FIR +
  BOTH_KEYS, flood/glass want no DRIVING_LICENCE); seven flags with exact thresholds
  (B2: EARLY < 15d, LATE > 7d, DUPLICATE ±3d excluding REJECTED/AUTO_CLOSED,
  TOTAL_LOSS > 75% IDV non-theft, HIGH_VALUE payout > ₹1,00,000, ZERO_DEP_EXHAUSTED,
  NCB_ADVISORY); triage is **first matching rule wins** R1→R8 (B3) — precedence, not
  scoring; notification outbox templates per outcome, with **no automatic message for
  REJECT_RECOMMENDED** ("a human must confirm a rejection before the customer is
  told") and SLA_BREACH addressed to the **ops lead** (B4); SLA job S1/S2/S3 (B5) —
  reminder when DOCS_PENDING with < 3 reminders and ≥ 72h since the last reminder,
  auto-close at 3 reminders + ≥ 15 days, breach in review statuses after **more than**
  48h. → The engine evaluates rules strictly in B3 order with one outcome; S1/S2 use
  "at least" (≥) while S3 uses "more than" (>) — boundary tests pin 72h/15d/48h to
  the second.
- **Part C**: exact endpoints and shapes — filing must return exactly
  `{claim_id, status, flags, estimated_payable_inr, missing_documents, notifications}`;
  `POST /api/admin/run-sla {"now": "2026-12-12T18:00:00"}` must return
  `{"actions": [{"claim_id", "action": "REMINDER_SENT" | "AUTO_CLOSED" | "SLA_BREACH"}]}`;
  **all timestamps are IST without a timezone suffix**. → A central clock module
  produces that exact format; the run-sla endpoint rejects malformed or timezoned
  `now` values with 422 and uses the supplied `now` for every written timestamp.

## Datasets (`data/`)

- **seed_claims.json** (13 claims): spans every status including the SLA-relevant
  `reminders_sent` / `last_reminder_at` fields — SLA state is per-claim data, so
  reset must restore it exactly (it does). Seed approved amounts became the ground
  truth for a dedicated test: the engine reproduces each payout from claim + policy
  data alone.
- **policies.json** (12 policies): IDV, zero-dep flag, NCB%, base OD premium and
  first-registration date per policy — this is where the M-9 NCB-at-stake formula
  was confirmed against real rows (e.g. MP-1006: 50% × 8000 = 4000).
- **garages.json** (11 garages with `network` flags): drives the cashless vs
  reimbursement wording in the customer app and rule R7's network requirement.
- **practice_claims.json / practice_expected.json** (7 claims): PC-5 (theft) still
  supplies `garage_id` (G-10), confirming the contract requires a garage for every
  claim type; PC-6's `mechanical_breakdown` cause confirmed that declaration causes
  are free text needing normalization (case/underscore) before exclusion matching.
  Expected outputs were used only as a verification target, never as constants.

## Practice checker (`check_practice.py`, unmodified)

- Resets the database to seed **before each practice claim**, files it, and compares
  five fields against `practice_expected.json`: `status`, `flags`,
  `estimated_payable_inr`, `missing_documents` and `notifications` (flags and
  missing documents compared as sorted lists; amounts within ±1). → Verification
  runs used a throwaway database on a separate port so the live demo database was
  never reset, and the filing response had to match the full field set — including
  the notification outbox — not just the status.
- Ends with a smoke call to `POST /api/admin/run-sla`. → Confirmed the endpoint and
  its exact response shape were mandatory; implemented in the final stage (16:44).

## External AI disclosure

ChatGPT and Claude were consulted for technical research, clarification of
requirements, evaluation of implementation alternatives, prompt refinement,
edge-case analysis and troubleshooting.

I made the final product and technical decisions, determined feature priorities
and directed the implementation process based on the provided problem statement
and business rules.

OpenCode was used as the primary implementation and testing tool through the
organizer-provided AI access.

External AI consultation was undertaken with verbal permission from the evaluator.
The development sessions and Git history have been retained for transparency.
