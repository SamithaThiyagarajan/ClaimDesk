"""ClaimDesk Level 2 deterministic triage engine.

Pure functions only: no database access, no clock access, no persistence.
`evaluate_claim` takes plain-data facts (claim, policy, garage network flag,
prior claims on the same policy and a reference time) and returns a fully
explainable decision. Sources: 02-rules Parts A (M-1..M-9) and B (B1..B3,
B4 notification behaviour) — formulas, thresholds, rounding and precedence
are implemented exactly as written there; nothing is tuned to practice data.

Financial arithmetic uses Decimal (integer rupees everywhere else). Rounding
is ROUND_HALF_UP to the nearest rupee, matching "round to the nearest rupee".

Sequence inside evaluate_claim:
  1. document check (B1)          4. risk flags (B2)
  2. exclusions (M-6)             5. payout estimate (M-2..M-5)
  3. eligibility (M-7)            6. triage, first match wins (B3/R1..R8)
Notifications (B4) are derived from the outcome by the caller-visible list.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from backend.app import constants


# ---------------------------------------------------------------- facts ---

@dataclass(frozen=True)
class EstimateLineFacts:
    item: str
    part_type: str
    amount_inr: int


@dataclass(frozen=True)
class ClaimFacts:
    claim_id: str
    policy_no: str
    claim_type: str
    incident_date: date
    reported_at: datetime
    declarations: dict            # the four declaration keys
    documents_submitted: tuple[str, ...]
    estimate: tuple[EstimateLineFacts, ...]


@dataclass(frozen=True)
class PolicyFacts:
    policy_no: str
    start_date: date
    end_date: date
    idv_inr: int
    zero_dep_addon: bool
    ncb_percent: int
    base_od_premium_inr: int
    first_registration_date: date


@dataclass(frozen=True)
class OtherClaimFacts:
    """A prior claim on the same policy (excluding the claim under evaluation)."""
    claim_id: str
    status: str
    incident_date: date


@dataclass(frozen=True)
class EngineDecision:
    status: str
    rule_id: str                  # "R1".."R8" (R8 catches everything left)
    reason: str                   # single human-readable sentence
    flags: list[str] = field(default_factory=list)
    missing_documents: list[str] = field(default_factory=list)
    estimated_payable_inr: int = 0
    ncb_at_stake_inr: int = 0
    notifications: list[str] = field(default_factory=list)  # B4 template names, in order
    breakdown: dict = field(default_factory=dict)           # financial calculation breakdown


# ------------------------------------------------------------- helpers ----

def _round_rupee(value: Decimal) -> int:
    """Nearest rupee, HALF_UP (the rules say 'round to the nearest rupee')."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def vehicle_age_months(first_registration: date, incident: date) -> int:
    """M-4: full months from first registration to the incident date.

    'A month counts as complete only when the day of the month has been
    reached' — so 2024-01-31 -> 2024-02-29 is 0 months, not 1.
    """
    months = (incident.year - first_registration.year) * 12 + (
        incident.month - first_registration.month
    )
    if incident.day < first_registration.day:
        months -= 1
    return max(months, 0)


def metal_depreciation_percent(age_months: int) -> int:
    """M-4 metal table; the last band is 'more than 60 months' -> 40%."""
    for upper, percent in constants.METAL_DEPRECIATION_TABLE:
        if age_months <= upper:
            return percent
    return constants.METAL_DEPRECIATION_MAX


def depreciation_percent(part_type: str, age_months: int) -> int:
    if part_type == "metal":
        return metal_depreciation_percent(age_months)
    return constants.PART_DEPRECIATION_PERCENT.get(part_type, 0)


def _normalized_cause(cause: str) -> str:
    """Lowercase with `_`/`-` turned into spaces, whitespace collapsed, so
    'mechanical_breakdown', 'mechanical breakdown' and 'Mechanical-Breakdown'
    all match the M-6 exclusion wording."""
    cleaned = str(cause or "").lower().replace("_", " ").replace("-", " ")
    return " ".join(cleaned.split())


def _exclusion_reasons(declarations: dict) -> list[str]:
    """M-6 exclusions that apply, as human-readable phrases (R2/M-6)."""
    reasons = []
    if not declarations.get("driver_had_valid_licence", True):
        reasons.append("the driver did not have a valid licence")
    if declarations.get("alcohol_involved", False):
        reasons.append("alcohol was involved")
    if declarations.get("commercial_use", False):
        reasons.append("the private car was being used commercially")
    cause = _normalized_cause(declarations.get("cause", ""))
    if "mechanical" in cause or "electrical" in cause:
        reasons.append("the cause was a mechanical or electrical breakdown")
    elif "wear" in cause:
        reasons.append("the cause was wear and tear")
    return reasons


def _policy_active(policy: PolicyFacts, incident: date) -> bool:
    """M-7: incident date must fall within [start_date, end_date], inclusive."""
    return policy.start_date <= incident <= policy.end_date


def _missing_documents(claim_type: str, submitted: tuple[str, ...]) -> list[str]:
    required = constants.REQUIRED_DOCUMENTS.get(claim_type, [])
    submitted_set = set(submitted)
    return [doc for doc in required if doc not in submitted_set]


# ------------------------------------------------------------ financial ---

def _payout_breakdown(claim: ClaimFacts, policy: PolicyFacts,
                      zero_dep_applies: bool) -> dict:
    """M-2/M-3/M-4/M-5 payout computation with a full, displayable breakdown.

    Non-theft: sum of each line after depreciation, minus the deductible,
    clamped to [0, IDV]. Theft (M-2): IDV minus the deductible, clamped the
    same way — the rules do not depreciate anything for theft.
    """
    idv = Decimal(policy.idv_inr)
    deductible = Decimal(constants.DEDUCTIBLE_INR)

    if claim.claim_type == "theft":
        payable = min(max(idv - deductible, Decimal(0)), idv)
        return {
            "basis": "theft (M-2): IDV minus deductible",
            "idv_inr": policy.idv_inr,
            "deductible_inr": constants.DEDUCTIBLE_INR,
            "estimated_payable_inr": _round_rupee(payable),
            "zero_dep_applied": False,
            "car_age_months": vehicle_age_months(policy.first_registration_date, claim.incident_date),
            "lines": [],
            "gross_total_inr": sum(line.amount_inr for line in claim.estimate),
        }

    age_months = vehicle_age_months(policy.first_registration_date, claim.incident_date)
    lines = []
    total_after = Decimal(0)
    gross = 0
    for line in claim.estimate:
        amount = Decimal(line.amount_inr)
        gross += line.amount_inr
        percent = 0 if zero_dep_applies else depreciation_percent(line.part_type, age_months)
        # Keep the exact value for the sum; round only for the human-readable
        # line display. The payout paragraph rounds the RESULT, once.
        after = amount * (Decimal(100) - Decimal(percent)) / Decimal(100)
        total_after += after
        lines.append({
            "item": line.item,
            "part_type": line.part_type,
            "amount_inr": line.amount_inr,
            "depreciation_percent": percent,
            "after_depreciation_inr": _round_rupee(after),
        })

    payable = min(max(total_after - deductible, Decimal(0)), idv)
    return {
        "basis": "per-line depreciation (M-4), minus deductible (M-3), capped at IDV (M-2)",
        "idv_inr": policy.idv_inr,
        "deductible_inr": constants.DEDUCTIBLE_INR,
        "estimated_payable_inr": _round_rupee(payable),
        "zero_dep_applied": zero_dep_applies,
        "car_age_months": age_months,
        "lines": lines,
        "gross_total_inr": gross,
        "total_after_depreciation_inr": _round_rupee(total_after),
    }


# ----------------------------------------------------------- evaluation ---

def evaluate_claim(
    *,
    claim: ClaimFacts,
    policy: PolicyFacts,
    garage_network: bool,
    other_claims: tuple[OtherClaimFacts, ...] = (),
    now: datetime | None = None,
) -> EngineDecision:
    """Evaluate one claim against the rules and return the full decision.

    `now` is the reference time. B2/B3 are defined on claim dates (incident,
    reported_at, policy dates), so it does not enter today's formulas; it is
    part of the signature because the SLA job (B5) evaluates with a given now
    and future rule changes may need it. Pure: no I/O of any kind.
    """
    missing = _missing_documents(claim.claim_type, claim.documents_submitted)

    # B2 flags are computed on every new claim. R1/R2 add their own flags.
    flags: set[str] = set()

    # --- eligibility (M-7) and exclusions (M-6) — the R1/R2 inputs ---
    active = _policy_active(policy, claim.incident_date)
    exclusions = _exclusion_reasons(claim.declarations)

    # --- zero-dep state (M-5): approved claims in this policy year ---
    approved_prior = [
        other for other in other_claims
        if other.status in constants.APPROVED_STATUSES
        and policy.start_date <= other.incident_date <= policy.end_date
    ]
    zero_dep_exhausted = policy.zero_dep_addon and len(approved_prior) >= constants.ZERO_DEP_CLAIM_LIMIT
    zero_dep_applies = policy.zero_dep_addon and not zero_dep_exhausted
    if zero_dep_exhausted:
        flags.add("ZERO_DEP_EXHAUSTED")

    # --- payout (computed even when documents are missing: R3 keeps it) ---
    breakdown = _payout_breakdown(claim, policy, zero_dep_applies)
    payable = breakdown["estimated_payable_inr"]

    # --- B2 date / value flags ---
    if (claim.incident_date - policy.start_date).days < constants.EARLY_CLAIM_DAYS:
        flags.add("EARLY_CLAIM")
    if (claim.reported_at.date() - claim.incident_date).days > constants.LATE_INTIMATION_DAYS:
        flags.add("LATE_INTIMATION")
    for other in other_claims:
        if other.status in ("REJECTED", "AUTO_CLOSED"):
            continue  # B2: rejected / auto-closed claims never duplicate-flag
        if other.claim_id == claim.claim_id:
            continue
        if abs((other.incident_date - claim.incident_date).days) <= constants.DUPLICATE_WINDOW_DAYS:
            flags.add("DUPLICATE_SUSPECTED")
            break
    if claim.claim_type != "theft":
        gross = Decimal(breakdown.get("gross_total_inr", 0))
        if gross > Decimal(constants.TOTAL_LOSS_RATIO) * Decimal(policy.idv_inr):
            flags.add("TOTAL_LOSS_CANDIDATE")
    ncb_stake = _round_rupee(
        Decimal(policy.ncb_percent) * Decimal(policy.base_od_premium_inr) / Decimal(100)
    )
    if payable > constants.HIGH_VALUE_INR:
        flags.add("HIGH_VALUE")

    # --- triage, first match wins (B3) ---
    notifications = ["ACK"]  # B4: any new claim gets the customer ACK
    if not active:
        flags.add("POLICY_INACTIVE")
        rule_id, status = "R1", "REJECT_RECOMMENDED"
        reason = (
            f"Policy {policy.policy_no} was not active on the incident date "
            f"(cover {policy.start_date} to {policy.end_date}, incident {claim.incident_date}) — rule R1."
        )
        payable = 0
        breakdown["estimated_payable_inr"] = 0
    elif exclusions:
        flags.add("EXCLUSION")
        rule_id, status = "R2", "REJECT_RECOMMENDED"
        reason = (
            "Exclusion applies (M-6): " + "; ".join(exclusions) + " — rule R2. "
            "A human must confirm any rejection before the customer is told (B4)."
        )
        payable = 0
        breakdown["estimated_payable_inr"] = 0
    elif missing:
        rule_id, status = "R3", "DOCS_PENDING"
        reason = (
            f"Required document(s) missing: {', '.join(missing)} — rule R3. "
            f"Estimated payable ₹{payable:,} is provisional until the checklist is complete."
        )
        notifications.append("DOCS_MISSING")
    elif claim.claim_type == "theft" or "TOTAL_LOSS_CANDIDATE" in flags or "HIGH_VALUE" in flags:
        rule_id, status = "R4", "SENIOR_REVIEW"
        triggers = []
        if claim.claim_type == "theft":
            triggers.append("theft")
        if "TOTAL_LOSS_CANDIDATE" in flags:
            triggers.append("gross estimate above 75% of IDV")
        if "HIGH_VALUE" in flags:
            triggers.append(f"estimated payout ₹{payable:,} above ₹{constants.HIGH_VALUE_INR:,}")
        reason = f"Senior review required: {'; '.join(triggers)} — rule R4."
    elif flags & {"EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED"}:
        rule_id, status = "R5", "MANUAL_REVIEW"
        names = {
            "EARLY_CLAIM": "incident within 15 days of policy start",
            "LATE_INTIMATION": "reported more than 7 days after the incident",
            "DUPLICATE_SUSPECTED": "another claim on this policy has an incident date within 3 days",
        }
        triggered = [names[f] for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED") if f in flags]
        reason = f"Manual review: {'; '.join(triggered)} — rule R5."
    elif ncb_stake > 0 and payable < ncb_stake:
        flags.add("NCB_ADVISORY")
        rule_id, status = "R6", "CUSTOMER_CONFIRMATION_PENDING"
        reason = (
            f"Estimated payout ₹{payable:,} is less than the no-claim bonus at stake "
            f"(₹{ncb_stake:,}) — the customer decides whether claiming is worth it — rule R6."
        )
        notifications.append("NCB_ADVISORY")
    elif payable <= constants.FAST_TRACK_MAX_INR and garage_network:
        rule_id, status = "R7", "FAST_TRACK_APPROVED"
        reason = (
            f"Estimated payout ₹{payable:,} ≤ ₹{constants.FAST_TRACK_MAX_INR:,} and the garage "
            f"is in the network — rule R7."
        )
        notifications.append("APPROVED")
    else:
        rule_id, status = "R8", "MANUAL_REVIEW"
        reason = (
            f"No special rule matched (payout ₹{payable:,}"
            + ("" if garage_network else ", non-network garage") + ") — rule R8."
        )

    ordered_flags = [f for f in constants.FLAG_ORDER if f in flags]
    return EngineDecision(
        status=status,
        rule_id=rule_id,
        reason=reason,
        flags=ordered_flags,
        missing_documents=missing,
        estimated_payable_inr=payable,
        ncb_at_stake_inr=ncb_stake,
        notifications=notifications,
        breakdown=breakdown,
    )
