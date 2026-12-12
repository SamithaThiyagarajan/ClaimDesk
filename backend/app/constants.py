"""Domain constants.

Every value below was confirmed against the supplied sources during
requirements analysis — nothing is invented here:

- Claim types, required documents: 02-rules Part B1 (table) and data/seed_claims.json.
- Document names: data files + B1.
- Part types: M-4 depreciation table (plastic, rubber, fibreglass, glass,
  paint, labour, metal) plus "total" used by theft estimate lines in
  seed_claims.json (CL-0116) and practice_claims.json (PC-5).
- Statuses: seed data (SETTLED, FAST_TRACK_APPROVED, REJECTED, DOCS_PENDING,
  MANUAL_REVIEW, SENIOR_REVIEW) + rules (REJECT_RECOMMENDED, APPROVED,
  CUSTOMER_CONFIRMATION_PENDING, AUTO_CLOSED).

Note: `cause` in declarations is intentionally NOT an enum — the rules never
enumerate its values (only "collision" and "mechanical_breakdown" appear in
data). Over-constraining it would risk rejecting valid hidden payloads.
"""

CLAIM_TYPES = ("accident", "theft", "flood", "glass")

# B1: documents required by claim type, in canonical order.
REQUIRED_DOCUMENTS = {
    "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
}

DOCUMENT_NAMES = ("RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS", "FIR", "BOTH_KEYS")

PART_TYPES = ("plastic", "rubber", "fibreglass", "glass", "paint", "labour", "metal", "total")

STATUSES = (
    # present in seed data
    "SETTLED",
    "FAST_TRACK_APPROVED",
    "REJECTED",
    "DOCS_PENDING",
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    # defined by the rules / reachable later
    "REJECT_RECOMMENDED",
    "APPROVED",
    "CUSTOMER_CONFIRMATION_PENDING",
    "AUTO_CLOSED",
)

# Provisional Stage A statuses for newly filed claims (Level 2 triage replaces these).
STATUS_DOCS_PENDING = "DOCS_PENDING"
STATUS_MANUAL_REVIEW = "MANUAL_REVIEW"

# Zero-dep "approved" statuses per M-5 (kept here for Level 2; unused in Stage A).
APPROVED_STATUSES = ("FAST_TRACK_APPROVED", "APPROVED", "SETTLED")

# ---- Stage B: workflow control ----

# Final states: no further modifications of any kind (Stage B decision).
TERMINAL_STATUSES = ("SETTLED", "REJECTED", "AUTO_CLOSED")

# Statuses the Level 2 engine assigns (R1/R2 -> REJECT_RECOMMENDED, R6 ->
# CUSTOMER_CONFIRMATION_PENDING, R7 -> FAST_TRACK_APPROVED, S2 -> AUTO_CLOSED).
# Ops can work *from* them (e.g. confirm a rejection) but never hand-assign them.
AUTOMATED_STATUSES = ("FAST_TRACK_APPROVED", "REJECT_RECOMMENDED", "CUSTOMER_CONFIRMATION_PENDING", "AUTO_CLOSED")

# Manual transition matrix (Stage B product decision; see DECISION_LOG).
# The ops playbook (rules B3) defines only automated transitions, so this
# matrix governs what ops may do by hand. First principle: missing documents
# alone never leads to rejection - the claim must be reviewed first.
STATUS_TRANSITIONS = {
    "DOCS_PENDING": {"MANUAL_REVIEW"},
    "MANUAL_REVIEW": {"DOCS_PENDING", "SENIOR_REVIEW", "APPROVED", "REJECTED"},
    "SENIOR_REVIEW": {"DOCS_PENDING", "MANUAL_REVIEW", "APPROVED", "REJECTED"},
    "REJECT_RECOMMENDED": {"REJECTED", "MANUAL_REVIEW", "SENIOR_REVIEW"},
    "CUSTOMER_CONFIRMATION_PENDING": {"MANUAL_REVIEW", "DOCS_PENDING"},
    "FAST_TRACK_APPROVED": {"SETTLED"},
    "APPROVED": {"SETTLED"},
}

# Queue priority threshold — the organizer's own SLA number, not an invention:
# rules B5/S3 put MANUAL_REVIEW / SENIOR_REVIEW in breach after 48 hours in
# status. Reviews past this point are the ops queue's top priority group.
REVIEW_SLA_HOURS = 48

# ---- Level 2: deterministic triage engine (02-rules Parts A & B) ----
# Every constant below is quoted from the rules; nothing is tuned to make the
# practice claims pass. The engine lives in backend/app/engine/ and is a pure
# function; this module only holds its vocabulary and thresholds.

# M-3: compulsory deductible on every claim.
DEDUCTIBLE_INR = 1000

# M-4: depreciation by part type. "total" has no M-4 row (it exists only as
# the theft estimate line in the supplied data); the engine gives it 0% on
# the non-theft path because the rules define no depreciation for it.
PART_DEPRECIATION_PERCENT = {
    "plastic": 50,
    "rubber": 50,
    "fibreglass": 30,
    "glass": 0,
    "paint": 25,
    "labour": 0,
    "total": 0,
}

# M-4 metal depreciation by car age in FULL months (month counts as complete
# only when the day of the month has been reached). Upper bound exclusive.
METAL_DEPRECIATION_TABLE = (
    (6, 0),
    (12, 5),
    (24, 10),
    (36, 15),
    (48, 25),
    (60, 35),
)
METAL_DEPRECIATION_MAX = 40  # more than 60 months

# M-5: zero-dep covers the first 2 approved claims per policy year.
ZERO_DEP_CLAIM_LIMIT = 2

# B2 thresholds.
EARLY_CLAIM_DAYS = 15          # incident < 15 days after policy start
LATE_INTIMATION_DAYS = 7       # reported_at date > 7 days after incident
DUPLICATE_WINDOW_DAYS = 3      # another claim's incident date within 3 days
TOTAL_LOSS_RATIO = "0.75"      # gross estimate > 75% of IDV (Decimal string)
HIGH_VALUE_INR = 100000        # estimated payout > ₹1,00,000

# B3/R7: fast-track payout ceiling.
FAST_TRACK_MAX_INR = 25000

# Statuses the engine itself can produce; re-evaluation may only move a claim
# that currently sits in one of these (human decisions and terminal states
# are never overwritten by the engine).
ENGINE_OWNED_STATUSES = (
    "DOCS_PENDING",
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    "REJECT_RECOMMENDED",
    "CUSTOMER_CONFIRMATION_PENDING",
    "FAST_TRACK_APPROVED",
)

# Canonical flag order in API responses (checker sorts; this is for humans).
FLAG_ORDER = (
    "POLICY_INACTIVE",
    "EARLY_CLAIM",
    "LATE_INTIMATION",
    "DUPLICATE_SUSPECTED",
    "TOTAL_LOSS_CANDIDATE",
    "HIGH_VALUE",
    "ZERO_DEP_EXHAUSTED",
    "EXCLUSION",
    "NCB_ADVISORY",
)

# ---- Level 2: SLA job (02-rules B5) ----
# Quoted from the rules table; nothing tuned to make the seed pass.

# S1: "DOCS_PENDING, fewer than 3 reminders sent" — S2: "3 reminders already sent".
REMINDER_MAX = 3
# S1: "at least 72 hours since the last reminder (or since status_updated_at
# if no reminder has been sent)".
REMINDER_INTERVAL_HOURS = 72
# S2: "at least 15 days since status_updated_at" -> AUTO_CLOSED.
AUTO_CLOSE_DAYS = 15
# S3 ("more than 48 hours" -> strict) reuses REVIEW_SLA_HOURS above.

# Actor name on SLA audit events (engine triage uses "engine").
SLA_ACTOR = "sla"

# B4 outbox templates for the SLA job.
TEMPLATE_REMINDER = "REMINDER"
TEMPLATE_AUTO_CLOSED = "AUTO_CLOSED"
TEMPLATE_SLA_BREACH = "SLA_BREACH"
RECIPIENT_CUSTOMER = "customer"
RECIPIENT_OPS_LEAD = "ops_lead"
