"""Deterministic rules: dates, status, ratio, deductible, payout, precedence. No model here."""
from dataclasses import dataclass
from typing import Optional

import _paths  # noqa: F401
from contracts import (ClaimRecord, DecisionOutcome, DeterministicComputationBlock,
                       PolicyRecord, CoverageFinding, FraudFinding, InjuryDamageFinding)

O = DecisionOutcome


def policy_in_force(claim: ClaimRecord, policy: PolicyRecord) -> bool:
    return policy.status == "ACTIVE" and policy.effective_date <= claim.loss_date <= policy.expiration_date


def repair_ratio(claim: ClaimRecord) -> float:
    return claim.estimated_repair_cost / claim.vehicle_acv


def exceeds_total_loss(claim: ClaimRecord) -> bool:
    return repair_ratio(claim) > claim.total_loss_threshold_pct  # POL-TL-6.1: "exceeds"


def net_payout(claim: ClaimRecord, policy: PolicyRecord, comprehensive: bool) -> float:
    limit = policy.comprehensive_limit if comprehensive else policy.collision_limit
    return round(max(0.0, min(claim.estimated_repair_cost, limit) - policy.deductible), 2)


def covered_payout(claim: ClaimRecord, policy: PolicyRecord, cited: list[str]) -> Optional[float]:
    """The amount the policy's covers give, or None if it cannot be told.

    The claim has no loss-type field, so the cited clauses must never set the amount. With both covers
    on the policy, both limits have to give the same amount. The citations can only block payment, when
    they name a cover and none of them is on the policy."""
    carried = [name for name, limit in (("POL-COLL", policy.collision_limit),
                                        ("POL-COMP", policy.comprehensive_limit)) if limit > 0]
    named = [name for name in ("POL-COLL", "POL-COMP") if any(c.startswith(name) for c in cited)]
    if named and not set(named) & set(carried):
        return None
    amounts = {net_payout(claim, policy, name == "POL-COMP") for name in carried}
    return amounts.pop() if len(amounts) == 1 else None


def hard_clauses(claim: ClaimRecord, policy: PolicyRecord) -> list[str]:
    """Clauses code applies on its own; they are handed to the model as facts."""
    ids = []
    if exceeds_total_loss(claim):
        ids.append("POL-TL-6.1")
    if claim.bodily_injury_claimed:
        ids.append("POL-BI-7.1")
    if claim.estimated_repair_cost <= policy.deductible:
        ids.append("POL-DED-2.2")
    return ids


def facts(claim: ClaimRecord, policy: PolicyRecord, in_force: bool, payout: Optional[float],
          cited: list[str]) -> DeterministicComputationBlock:
    return DeterministicComputationBlock(
        policy_active_on_loss_date=in_force,
        repair_to_acv_ratio=round(repair_ratio(claim), 4),
        exceeds_total_loss_threshold=exceeds_total_loss(claim),
        calculated_net_payout=payout,
        cited_clause_ids=cited,
    )


@dataclass
class Resolution:
    outcome: DecisionOutcome
    by_hard_rule: bool          # True when code alone fixes the outcome, whatever the model says
    clause_ids: list[str]       # clauses behind a code-owned outcome
    payout: Optional[float]


def resolve(claim: ClaimRecord, policy: PolicyRecord, coverage: CoverageFinding,
            fraud: FraudFinding, injury: InjuryDamageFinding) -> Resolution:
    """Precedence: fraud, then total loss or injury, then denial, then approval."""
    if fraud.suspected:
        return Resolution(O.ESCALATE_FRAUD, False, [], None)
    hard_tl = exceeds_total_loss(claim)
    if hard_tl or claim.bodily_injury_claimed:
        ids = (["POL-TL-6.1"] if hard_tl else []) + (["POL-BI-7.1"] if claim.bodily_injury_claimed else [])
        return Resolution(O.ESCALATE_TOTAL_LOSS_INJURY, True, ids, None)
    if injury.injury_indicated or injury.structural_damage_indicated:
        return Resolution(O.ESCALATE_TOTAL_LOSS_INJURY, False, [], None)
    if claim.estimated_repair_cost <= policy.deductible:
        return Resolution(O.DENY, True, ["POL-DED-2.2"], 0.0)
    if not coverage.covered:
        return Resolution(O.DENY, False, [], 0.0)
    payout = covered_payout(claim, policy, coverage.cited_clause_ids)
    if payout is None:  # never approve an amount that depends on which clauses the model cited
        return Resolution(O.MANUAL_REVIEW, False, [], None)
    return Resolution(O.APPROVE, False, [], payout)
