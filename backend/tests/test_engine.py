"""Pure-engine unit tests (Level 2): every rule, precedence, exact threshold
boundaries, vehicle-age table edges, depreciation, zero-dep exhaustion and
payout limits. Expectations are derived from the rules text (02-rules Parts
A & B), never from practice data."""
from datetime import date, datetime

from backend.app.engine import (
    ClaimFacts,
    EstimateLineFacts,
    OtherClaimFacts,
    PolicyFacts,
    evaluate_claim,
    metal_depreciation_percent,
    vehicle_age_months,
)

# Fixed reference policy: fresh car (no metal depreciation), no zero-dep,
# NCB 20% on a 10000 premium (stake 2000), IDV 400000, cover all of 2026.
POLICY = PolicyFacts(
    policy_no="MP-TEST",
    start_date=date(2026, 1, 1),
    end_date=date(2026, 12, 31),
    idv_inr=400000,
    zero_dep_addon=False,
    ncb_percent=20,
    base_od_premium_inr=10000,
    first_registration_date=date(2026, 1, 1),
)

FULL_DOCS = ("RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS")


def claim(estimate=(("Part", "glass", 5000),), docs=FULL_DOCS, incident=date(2026, 6, 15),
          reported=date(2026, 6, 15), declarations=None, claim_type="accident", cid="CL-TEST"):
    return ClaimFacts(
        claim_id=cid,
        policy_no="MP-TEST",
        claim_type=claim_type,
        incident_date=incident,
        reported_at=datetime.combine(reported, datetime.min.time()),
        declarations=declarations or {
            "driver_had_valid_licence": True, "alcohol_involved": False,
            "commercial_use": False, "cause": "collision",
        },
        documents_submitted=docs,
        estimate=tuple(EstimateLineFacts(i, p, a) for i, p, a in estimate),
    )


def evaluate(c, *, others=(), policy=POLICY, network=True):
    return evaluate_claim(claim=c, policy=policy, garage_network=network, other_claims=others)


# ---------------------------------------------------------------- M-4 age ---

def test_vehicle_age_counts_full_months_only():
    # a month counts only when the day of the month has been reached
    assert vehicle_age_months(date(2024, 1, 31), date(2024, 2, 29)) == 0
    assert vehicle_age_months(date(2024, 1, 31), date(2024, 3, 31)) == 2
    assert vehicle_age_months(date(2024, 1, 10), date(2024, 2, 10)) == 1
    assert vehicle_age_months(date(2024, 1, 10), date(2024, 2, 9)) == 0
    assert vehicle_age_months(date(2020, 5, 20), date(2026, 11, 1)) == 77  # 6y6m, day not reached


def test_metal_depreciation_table_edges():
    # exact band boundaries: <=6 0%, 7-12 5%, 13-24 10%, 25-36 15%, 37-48 25%, 49-60 35%, >60 40%
    assert [metal_depreciation_percent(m) for m in (0, 6)] == [0, 0]
    assert [metal_depreciation_percent(m) for m in (7, 12)] == [5, 5]
    assert [metal_depreciation_percent(m) for m in (13, 24)] == [10, 10]
    assert [metal_depreciation_percent(m) for m in (25, 36)] == [15, 15]
    assert [metal_depreciation_percent(m) for m in (37, 48)] == [25, 25]
    assert [metal_depreciation_percent(m) for m in (49, 60)] == [35, 35]
    assert metal_depreciation_percent(61) == 40
    assert metal_depreciation_percent(200) == 40


def test_metal_depreciation_by_car_age_in_payout():
    # car registered 2025-01-15, incident 2026-08-01 -> 18 full months -> metal 10%
    policy = POLICY.__class__(**{**POLICY.__dict__, "first_registration_date": date(2025, 1, 15)})
    c = claim(estimate=(("Door", "metal", 10000), ("Labour", "labour", 2000)))
    decision = evaluate(c, policy=policy)
    # 10000*90% + 2000 - 1000 = 10000
    assert decision.estimated_payable_inr == 10000
    assert decision.breakdown["lines"][0]["depreciation_percent"] == 10


# ------------------------------------------------------ M-2/M-3/M-4 payout ---

def test_payout_per_line_depreciation_minus_deductible():
    # glass 0%, labour 0%: 5000 + 1000 - 1000 = 5000
    c = claim(estimate=(("Windshield", "glass", 5000), ("Labour", "labour", 1000)))
    assert evaluate(c).estimated_payable_inr == 5000


def test_payout_rounds_once_at_the_end():
    # exact: 3333*50% = 1666.5, 3333*75% = 2499.75, labour 1000 -> 5166.25 - 1000
    # = 4166.25 -> 4166 (round the RESULT once, not each line)
    c = claim(estimate=(("A", "plastic", 3333), ("B", "paint", 3333), ("C", "labour", 1000)))
    assert evaluate(c).estimated_payable_inr == 4166


def test_payout_never_negative_and_capped_at_idv():
    # tiny estimate: 200 - 1000 < 0 -> 0
    assert evaluate(claim(estimate=(("Trim", "glass", 200),))).estimated_payable_inr == 0
    # huge glass estimate: 501000 - 1000 > IDV 400000 -> capped at 400000
    decision = evaluate(claim(estimate=(("Shell", "glass", 501000),)))
    assert decision.estimated_payable_inr == 400000


def test_theft_payout_is_idv_minus_deductible():
    c = claim(estimate=(("Vehicle (theft)", "total", 12345),), claim_type="theft",
              docs=("RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"))
    decision = evaluate(c)
    assert decision.estimated_payable_inr == 399000  # IDV 400000 - 1000
    assert decision.breakdown["basis"].startswith("theft")


def test_zero_dep_suppresses_all_depreciation():
    policy = POLICY.__class__(**{**POLICY.__dict__, "zero_dep_addon": True})
    c = claim(estimate=(("Bumper", "plastic", 8000), ("Paint", "paint", 4000), ("Labour", "labour", 2000)))
    decision = evaluate(c, policy=policy)
    assert decision.estimated_payable_inr == 13000  # (8000+4000+2000) - 1000, no depreciation
    assert decision.breakdown["zero_dep_applied"] is True


def test_zero_dep_exhausted_after_two_approved_claims():
    policy = POLICY.__class__(**{**POLICY.__dict__, "zero_dep_addon": True})
    priors = (
        OtherClaimFacts("CL-A", "SETTLED", date(2026, 2, 1)),
        OtherClaimFacts("CL-B", "FAST_TRACK_APPROVED", date(2026, 3, 1)),
    )
    c = claim(estimate=(("Bumper", "plastic", 8000), ("Labour", "labour", 2000)))
    decision = evaluate(c, others=priors, policy=policy)
    assert "ZERO_DEP_EXHAUSTED" in decision.flags
    # depreciation applies again: 8000*50% + 2000 - 1000 = 5000
    assert decision.estimated_payable_inr == 5000


def test_zero_dep_count_uses_policy_year_and_approved_statuses():
    policy = POLICY.__class__(**{**POLICY.__dict__, "zero_dep_addon": True})
    # one approved IN year, one approved BEFORE the policy year, one DOCS_PENDING in year
    priors = (
        OtherClaimFacts("CL-A", "SETTLED", date(2025, 12, 31)),      # outside the year
        OtherClaimFacts("CL-B", "APPROVED", date(2026, 2, 1)),       # counts (1st)
        OtherClaimFacts("CL-C", "DOCS_PENDING", date(2026, 3, 1)),   # not approved
    )
    c = claim(estimate=(("Bumper", "plastic", 8000),))
    decision = evaluate(c, others=priors, policy=policy)
    assert "ZERO_DEP_EXHAUSTED" not in decision.flags  # only 1 approved in-year
    assert decision.estimated_payable_inr == 7000      # zero-dep still applies


# ---------------------------------------------------------------- B2 flags ---

def test_early_claim_boundary():
    # incident 14 days after start -> flag; exactly 15 days -> no flag ("less than 15")
    early = claim(incident=date(2026, 1, 15))
    assert "EARLY_CLAIM" in evaluate(early).flags
    on_edge = claim(incident=date(2026, 1, 16))
    assert "EARLY_CLAIM" not in evaluate(on_edge).flags


def test_late_intimation_boundary():
    # reported date 8 days after the incident -> flag; exactly 7 -> no flag
    assert "LATE_INTIMATION" in evaluate(claim(reported=date(2026, 6, 23))).flags
    assert "LATE_INTIMATION" not in evaluate(claim(reported=date(2026, 6, 22))).flags


def test_duplicate_suspected_window_and_exclusions():
    siblings = (OtherClaimFacts("CL-S1", "MANUAL_REVIEW", date(2026, 6, 18)),)
    # exactly 3 days apart -> flagged
    assert "DUPLICATE_SUSPECTED" in evaluate(claim(), others=siblings).flags
    # 4 days apart -> not
    far = (OtherClaimFacts("CL-S2", "MANUAL_REVIEW", date(2026, 6, 19)),)
    assert "DUPLICATE_SUSPECTED" not in evaluate(claim(), others=far).flags
    # rejected / auto-closed siblings never duplicate-flag
    rejected = (OtherClaimFacts("CL-S3", "REJECTED", date(2026, 6, 15)),)
    assert "DUPLICATE_SUSPECTED" not in evaluate(claim(), others=rejected).flags
    closed = (OtherClaimFacts("CL-S4", "AUTO_CLOSED", date(2026, 6, 15)),)
    assert "DUPLICATE_SUSPECTED" not in evaluate(claim(), others=closed).flags


def test_total_loss_candidate_boundary():
    # gross estimate > 75% of IDV (400000 -> 300000): exactly 300000 -> no flag
    edge = claim(estimate=(("Shell", "glass", 300000),))
    assert "TOTAL_LOSS_CANDIDATE" not in evaluate(edge).flags
    over = claim(estimate=(("Shell", "glass", 300001),))
    assert "TOTAL_LOSS_CANDIDATE" in evaluate(over).flags


def test_total_loss_never_flags_for_theft():
    c = claim(estimate=(("Vehicle (theft)", "total", 500000),), claim_type="theft",
              docs=("RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"))
    assert "TOTAL_LOSS_CANDIDATE" not in evaluate(c).flags


def test_high_value_boundary():
    # payout > 100000: glass 101001 - 1000 = 100001 -> flag; 101000 -> 100000 -> no flag
    assert "HIGH_VALUE" in evaluate(claim(estimate=(("Shell", "glass", 101001),))).flags
    assert "HIGH_VALUE" not in evaluate(claim(estimate=(("Shell", "glass", 101000),))).flags


# ---------------------------------------------------------------- M-6 / M-7 ---

def test_policy_active_bounds_are_inclusive():
    # M-7: incident on start_date or end_date is INSIDE the cover window
    first_day = evaluate(claim(incident=date(2026, 1, 1)))
    assert first_day.rule_id != "R1"          # active on day one (it IS early -> R5)
    assert "POLICY_INACTIVE" not in first_day.flags
    assert evaluate(claim(incident=date(2026, 12, 31))).rule_id == "R7"  # last covered day
    day_after = claim(incident=date(2027, 1, 1), reported=date(2027, 1, 1))
    decision = evaluate(day_after)
    assert decision.rule_id == "R1"
    assert decision.status == "REJECT_RECOMMENDED"
    assert "POLICY_INACTIVE" in decision.flags
    assert decision.estimated_payable_inr == 0


def test_every_exclusion_sets_r2_with_zero_payout():
    cases = [
        {"driver_had_valid_licence": False, "alcohol_involved": False, "commercial_use": False, "cause": "collision"},
        {"driver_had_valid_licence": True, "alcohol_involved": True, "commercial_use": False, "cause": "collision"},
        {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": True, "cause": "collision"},
        {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "mechanical_breakdown"},
        {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "electrical fault"},
        {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "Wear and Tear"},
        {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "wear_and_tear"},
    ]
    for declarations in cases:
        decision = evaluate(claim(declarations=declarations))
        assert decision.rule_id == "R2", declarations
        assert decision.status == "REJECT_RECOMMENDED"
        assert "EXCLUSION" in decision.flags
        assert decision.estimated_payable_inr == 0


def test_non_exclusion_causes_do_not_trigger_r2():
    for cause in ("collision", "flood damage", "stone chip", "falling tree"):
        decision = evaluate(claim(declarations={
            "driver_had_valid_licence": True, "alcohol_involved": False,
            "commercial_use": False, "cause": cause,
        }))
        assert decision.rule_id != "R2", cause


# ------------------------------------------------------------ B3 precedence ---

def test_rule_precedence_first_match_wins():
    # R1 beats R2: inactive policy AND an exclusion
    c = claim(incident=date(2027, 1, 1), reported=date(2027, 1, 1),
              declarations={"driver_had_valid_licence": False, "alcohol_involved": False,
                            "commercial_use": False, "cause": "collision"})
    assert evaluate(c).rule_id == "R1"
    # R2 beats R3: exclusion AND missing documents
    c = claim(docs=("RC",), declarations={
        "driver_had_valid_licence": True, "alcohol_involved": True,
        "commercial_use": False, "cause": "collision"})
    decision = evaluate(c)
    assert decision.rule_id == "R2"
    assert decision.missing_documents == ["DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"]
    # R3 beats R4: theft with missing documents stays DOCS_PENDING
    c = claim(claim_type="theft", docs=("RC",),
              estimate=(("Vehicle (theft)", "total", 400000),))
    assert evaluate(c).rule_id == "R3"
    # R4 beats R5: theft that is also reported late goes to SENIOR_REVIEW
    c = claim(claim_type="theft", docs=("RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"),
              incident=date(2026, 6, 1), reported=date(2026, 6, 20),
              estimate=(("Vehicle (theft)", "total", 400000),))
    decision = evaluate(c)
    assert decision.rule_id == "R4" and decision.status == "SENIOR_REVIEW"
    assert "LATE_INTIMATION" in decision.flags  # flag still recorded
    # R5 beats R6: early claim with a tiny payout -> MANUAL_REVIEW, not NCB hold
    policy = POLICY.__class__(**{**POLICY.__dict__, "ncb_percent": 45})
    c = claim(incident=date(2026, 1, 5), estimate=(("Trim", "glass", 2000),))
    assert evaluate(c, policy=policy).rule_id == "R5"


def test_r8_fallback_for_non_network_garage():
    c = claim(estimate=(("Windshield", "glass", 5000),))
    decision = evaluate(c, network=False)
    assert decision.rule_id == "R8" and decision.status == "MANUAL_REVIEW"


# ------------------------------------------------------- R6 / R7 boundaries ---

def test_r6_nlb_boundary_payout_strictly_less_than_stake():
    # stake = 20% * 10000 = 2000. glass 3000 - 1000 = 2000 == stake -> NOT R6
    equal = claim(estimate=(("Windshield", "glass", 3000),))
    decision = evaluate(equal)
    assert decision.rule_id == "R7"  # 2000 <= 25000 at a network garage
    assert "NCB_ADVISORY" not in decision.flags
    # glass 2500 - 1000 = 1500 < 2000 -> R6
    below = claim(estimate=(("Windshield", "glass", 2500),))
    decision = evaluate(below)
    assert decision.rule_id == "R6"
    assert decision.status == "CUSTOMER_CONFIRMATION_PENDING"
    assert "NCB_ADVISORY" in decision.flags
    assert decision.notifications == ["ACK", "NCB_ADVISORY"]
    assert decision.ncb_at_stake_inr == 2000


def test_r6_skipped_when_ncb_is_zero():
    policy = POLICY.__class__(**{**POLICY.__dict__, "ncb_percent": 0})
    c = claim(estimate=(("Windshield", "glass", 2500),))
    decision = evaluate(c, policy=policy)
    assert decision.rule_id == "R7"  # stake 0 -> R6 cannot match
    assert "NCB_ADVISORY" not in decision.flags


def test_ncb_stake_rounded_to_nearest_rupee():
    # 17% of 9876 = 1678.92 -> 1679
    policy = POLICY.__class__(**{**POLICY.__dict__, "ncb_percent": 17, "base_od_premium_inr": 9876})
    c = claim(estimate=(("Windshield", "glass", 2000),))  # payout 1000 < 1679
    assert evaluate(c, policy=policy).ncb_at_stake_inr == 1679


def test_r7_fast_track_boundary():
    # payout exactly 25000 -> fast-track (network); 25001 -> R8
    at_limit = claim(estimate=(("Shell", "glass", 26000),))
    assert evaluate(at_limit).rule_id == "R7"
    over_limit = claim(estimate=(("Shell", "glass", 26001),))
    assert evaluate(over_limit).rule_id == "R8"


# ------------------------------------------------------------ B1 documents ---

def test_missing_documents_by_claim_type():
    for claim_type, docs, expected in (
        ("accident", ("RC", "DRIVING_LICENCE"), ["REPAIR_ESTIMATE", "PHOTOS"]),
        ("theft", ("RC", "DRIVING_LICENCE", "FIR"), ["BOTH_KEYS"]),
        ("flood", ("RC",), ["PHOTOS", "REPAIR_ESTIMATE"]),
        ("glass", ("RC", "PHOTOS", "REPAIR_ESTIMATE"), []),
    ):
        c = claim(claim_type=claim_type, docs=docs)
        decision = evaluate(c)
        assert decision.missing_documents == expected, claim_type
        if expected:
            assert decision.rule_id == "R3"
            assert decision.notifications == ["ACK", "DOCS_MISSING"]
            # R3 keeps the provisional payout (M-2: theft -> IDV - deductible;
            # other types -> per-line depreciation minus deductible)
            if claim_type == "theft":
                assert decision.estimated_payable_inr == 399000
            else:
                assert decision.estimated_payable_inr == 4000  # 5000 - 1000


# ------------------------------------------------------------ B4 notifications --

def test_notifications_per_outcome():
    assert evaluate(claim()).notifications == ["ACK", "APPROVED"]  # R7
    assert evaluate(claim(estimate=(("Shell", "glass", 300001),))).notifications == ["ACK"]  # R4
    assert evaluate(claim(incident=date(2026, 1, 5))).notifications == ["ACK"]  # R5
    assert evaluate(claim(declarations={
        "driver_had_valid_licence": True, "alcohol_involved": True,
        "commercial_use": False, "cause": "collision"})).notifications == ["ACK"]  # R2: never auto-notify
    assert evaluate(claim(docs=("RC",))).notifications == ["ACK", "DOCS_MISSING"]  # R3
