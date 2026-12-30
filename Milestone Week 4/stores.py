"""The synthetic client systems (claims, policy, documents) and the co-pilot's drafts.

Loaded from the evaluation cases; only claim, policy and documents are taken, never the expected answers.
Drafts live in memory locally and in DynamoDB when CLAIMSENSE_DRAFTS_TABLE is set. Every write names the
version it was read at, so two requests cannot silently overwrite each other.
"""
import json
import os
from dataclasses import asdict, dataclass
from typing import Optional

import _paths
import contracts as c


class ClientSystems:
    def __init__(self, path=_paths.WEEK2 / "cases_v2.json"):
        cases = json.loads(path.read_text())["cases"]
        self._claims = {x["claim"]["claim_id"]: c.ClaimRecord.model_validate(x["claim"]) for x in cases}
        self._policies = {x["policy"]["policy_id"]: c.PolicyRecord.model_validate(x["policy"]) for x in cases}
        self._documents = [c.ClaimDocument.model_validate(d) for x in cases for d in x["documents"]]

    def claim(self, claim_id: str) -> Optional[c.ClaimRecord]:
        return self._claims.get(claim_id)

    def policy(self, policy_id: str) -> c.PolicyRecord:
        return self._policies[policy_id]

    def claim_ids(self) -> list[str]:
        return sorted(self._claims)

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
    version: int = 0  # 0 means not stored yet

    def dumps(self) -> str:
        return json.dumps({**asdict(self), "response": self.response.model_dump(mode="json")})

    @classmethod
    def loads(cls, text: str) -> "Draft":
        data = json.loads(text)
        data["response"] = c.AdjudicationResponse.model_validate(data["response"])
        data["outcome"] = c.DecisionOutcome(data["outcome"]) if data["outcome"] else None
        return cls(**data)


class Conflict(Exception):
    """The draft changed after it was read."""


class Drafts:
    def __init__(self):
        self._by_claim: dict[str, str] = {}

    def get(self, claim_id: str) -> Optional[Draft]:
        text = self._by_claim.get(claim_id)
        return Draft.loads(text) if text else None

    def all(self) -> dict[str, Draft]:
        return {claim_id: Draft.loads(text) for claim_id, text in self._by_claim.items()}

    def put(self, claim_id: str, draft: Draft) -> None:
        """Store `draft` if nothing was written since it was read (or, for a new one, at `version`)."""
        current = self.get(claim_id)
        if (current.version if current else 0) != draft.version:
            raise Conflict(claim_id)
        draft.version += 1
        self._by_claim[claim_id] = draft.dumps()


class DynamoDrafts(Drafts):
    def __init__(self, table: str, client=None):
        if client is None:
            import boto3
            client = boto3.client("dynamodb")
        self.table, self.client = table, client

    def get(self, claim_id: str) -> Optional[Draft]:
        item = self.client.get_item(TableName=self.table, Key={"claim_id": {"S": claim_id}},
                                    ConsistentRead=True).get("Item")
        return Draft.loads(item["draft"]["S"]) if item else None

    def all(self) -> dict[str, Draft]:
        found, more = {}, {}
        while True:  # one item per adjudicated claim, so a scan stays small
            page = self.client.scan(TableName=self.table, ConsistentRead=True, **more)
            found.update({i["claim_id"]["S"]: Draft.loads(i["draft"]["S"]) for i in page.get("Items", [])})
            if "LastEvaluatedKey" not in page:
                return found
            more = {"ExclusiveStartKey": page["LastEvaluatedKey"]}

    def put(self, claim_id: str, draft: Draft) -> None:
        if draft.version:
            condition = {"ConditionExpression": "version = :v",
                         "ExpressionAttributeValues": {":v": {"N": str(draft.version)}}}
        else:
            condition = {"ConditionExpression": "attribute_not_exists(claim_id)"}
        draft.version += 1
        item = {"claim_id": {"S": claim_id}, "version": {"N": str(draft.version)}, "draft": {"S": draft.dumps()}}
        try:
            self.client.put_item(TableName=self.table, Item=item, **condition)
        except self.client.exceptions.ConditionalCheckFailedException:
            raise Conflict(claim_id) from None


def default_drafts() -> Drafts:
    table = os.environ.get("CLAIMSENSE_DRAFTS_TABLE")
    return DynamoDrafts(table) if table else Drafts()
