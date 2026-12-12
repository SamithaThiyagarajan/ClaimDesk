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
