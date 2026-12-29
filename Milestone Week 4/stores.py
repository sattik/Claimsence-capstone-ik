"""The synthetic client systems (claims, policy, documents) and the co-pilot's drafts.

Loaded from the evaluation cases; only claim, policy and documents are taken, never the expected answers.
Drafts live in memory, so they last as long as the process. The AWS deployment needs a durable store.
"""
import json
from dataclasses import dataclass
from typing import Optional

import _paths
import contracts as c


class ClientSystems:
    def __init__(self, path=_paths.WEEK2 / "cases_v1.json"):
        cases = json.loads(path.read_text())["cases"]
        self._claims = {x["claim"]["claim_id"]: c.ClaimRecord.model_validate(x["claim"]) for x in cases}
        self._policies = {x["policy"]["policy_id"]: c.PolicyRecord.model_validate(x["policy"]) for x in cases}
        self._documents = [c.ClaimDocument.model_validate(d) for x in cases for d in x["documents"]]

    def claim(self, claim_id: str) -> Optional[c.ClaimRecord]:
        return self._claims.get(claim_id)

    def policy(self, policy_id: str) -> c.PolicyRecord:
        return self._policies[policy_id]

    def documents(self, claim_id: str) -> list[c.ClaimDocument]:
        return [d for d in self._documents if d.claim_id == claim_id]


@dataclass
class Draft:
    key: str
    response: c.AdjudicationResponse
    status: str = "DRAFT"  # DRAFT, AWAITING_SENIOR_APPROVAL or FINAL
    first_approver: Optional[str] = None
    senior_approver: Optional[str] = None
    outcome: Optional[c.DecisionOutcome] = None
    payout: Optional[float] = None


class Drafts:
    def __init__(self):
        self._by_claim: dict[str, Draft] = {}

    def get(self, claim_id: str) -> Optional[Draft]:
        return self._by_claim.get(claim_id)

    def put(self, claim_id: str, draft: Draft) -> None:
        self._by_claim[claim_id] = draft
