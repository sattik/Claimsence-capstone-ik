"""Run from this folder: python3 test_contracts.py"""
import json
from pathlib import Path

from pydantic import ValidationError

import contracts as c

cases = json.loads((Path(__file__).parent / "cases_v1.json").read_text())["cases"]
keys = set()
for case in cases:
    claim = c.ClaimRecord.model_validate(case["claim"])
    policy = c.PolicyRecord.model_validate(case["policy"])
    documents = [c.ClaimDocument.model_validate(d) for d in case["documents"]]
    c.DocumentRetrievalResponse(request_id="r", claim_id=claim.claim_id, documents=documents)
    assert policy.policy_id == claim.policy_id, case["case_id"]
    key = c.make_idempotency_key(claim, policy, documents)
    assert key == c.make_idempotency_key(claim, policy, documents[::-1]), case["case_id"]
    keys.add(key)
assert len(keys) == len(cases), "two cases share an idempotency key"

facts = c.DeterministicComputationBlock(
    policy_active_on_loss_date=False, repair_to_acv_ratio=0.2,
    exceeds_total_loss_threshold=False, calculated_net_payout=0.0,
    cited_clause_ids=["POL-TERM-1.0"])
base = dict(claim_id="CLM-006", final_outcome="DENY", decision_reason="policy lapsed", deterministic_facts=facts)
def rejected(model, **kwargs):
    try:
        model(**kwargs)
    except ValidationError:
        return
    raise AssertionError(f"{model.__name__} accepted {kwargs}")


c.AdjudicationResponse(decided_by="DETERMINISTIC_CODE", requires_senior_approval=False, **base)
rejected(c.AdjudicationResponse, decided_by="OPENAI_AGENT_MODEL", requires_senior_approval=False, **base)
rejected(c.AdjudicationResponse, decided_by="DETERMINISTIC_FALLBACK", requires_senior_approval=False, **base)

# approval limit
assert not c.needs_senior_approval("APPROVE", 2000.0)
assert c.needs_senior_approval("APPROVE", 2000.01)
assert not c.needs_senior_approval("DENY", 9000.0)
senior = [x["case_id"] for x in cases
          if c.needs_senior_approval(x["expected"]["decision"], x["expected"].get("deterministic_net_payout"))]

first = c.RequestContext(request_id="r", user_id="ADJ-101", role="adjuster")
boss = c.RequestContext(request_id="r", user_id="SR-1", role="senior_adjuster")
confirm = dict(claim_id="CLM-001", draft_idempotency_key="a" * 64,
               confirmed_outcome="APPROVE", confirmed_net_payout=2700.0)
c.ConfirmationWriteRequest(context=boss, first_approver_id="ADJ-101", **confirm)
rejected(c.ConfirmationWriteRequest, context=first, first_approver_id="ADJ-102", **confirm)
rejected(c.ConfirmationWriteRequest, context=boss, first_approver_id="SR-1", **confirm)

print(f"OK: {len(cases)} cases validate; senior approval needed for {senior}")
