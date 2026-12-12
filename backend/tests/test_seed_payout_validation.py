"""Seed approved amounts as engine validation: for every seed claim carrying
an approved_amount_inr, the Level 2 engine must reproduce that figure from
the claim + policy data alone. Both sides come from the database — nothing
is hard-coded — so this doubles as a regression net for the payout formula
(per-line depreciation, deductible, IDV cap, zero-dep state)."""
from backend.app.engine import evaluate_claim
from backend.app.models import Claim
from backend.app.services.evaluation_service import build_facts


def test_engine_reproduces_every_seed_approved_amount(client, db):
    checked = 0
    for claim in db.query(Claim).all():
        if claim.approved_amount_inr is None:
            continue
        facts = build_facts(db, claim)
        assert facts is not None
        decision = evaluate_claim(
            claim=facts[0], policy=facts[1], garage_network=facts[2],
            other_claims=facts[3], now=claim.reported_at,
        )
        assert decision.estimated_payable_inr == claim.approved_amount_inr, (
            f"{claim.claim_id}: engine said {decision.estimated_payable_inr}, "
            f"seed recorded {claim.approved_amount_inr}"
        )
        checked += 1
    # guard: the seed really contains several settled/fast-tracked claims
    assert checked >= 5
