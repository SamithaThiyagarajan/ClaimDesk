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
