import hashlib
import json
from datetime import date, datetime
from enum import Enum
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


NonNegativeAmount = Annotated[float, Field(ge=0)]
PositiveAmount = Annotated[float, Field(gt=0)]
ThresholdFraction = Annotated[float, Field(gt=0, le=1)]
Confidence = Annotated[float, Field(ge=0, le=1)]


# Guardrail: an approval paying more than this needs a second, senior adjuster.
SENIOR_APPROVAL_LIMIT = 2000.0


class DecisionOutcome(str, Enum):
    APPROVE = "APPROVE"
    DENY = "DENY"
    ESCALATE_TOTAL_LOSS_INJURY = "ESCALATE_TOTAL_LOSS_INJURY"
    ESCALATE_FRAUD = "ESCALATE_FRAUD"
    MANUAL_REVIEW = "MANUAL_REVIEW"  # no first decision: the model or a check failed


def needs_senior_approval(outcome: DecisionOutcome, net_payout: Optional[float]) -> bool:
    return outcome == DecisionOutcome.APPROVE and (net_payout or 0.0) > SENIOR_APPROVAL_LIMIT


DecidedBy = Literal["DETERMINISTIC_CODE", "OPENAI_AGENT_MODEL", "DETERMINISTIC_FALLBACK"]


# --- Common request context ---
class RequestContext(BaseModel):
    """Set by the gateway from the verified token, never from the request body or document text."""

    request_id: str
    user_id: str
    role: Literal["adjuster", "senior_adjuster", "qa_lead"]


class AccessRefused(BaseModel):
    """Returned by every system when the user is not entitled. Carries no claim data."""

    request_id: str
    error: Literal["REFUSED_UNAUTHORIZED"] = "REFUSED_UNAUTHORIZED"
    http_status: Literal[403] = 403


# --- 1. Policy Administration System (PAS) Contract ---
class PolicyRecord(BaseModel):
    policy_id: str = Field(..., pattern=r"^POL-\d+$")
    status: Literal["ACTIVE", "LAPSED", "CANCELLED"]
    effective_date: date
    expiration_date: date
    collision_limit: NonNegativeAmount = 0.0
    comprehensive_limit: NonNegativeAmount = 0.0
    bodily_injury_limit: NonNegativeAmount = 0.0
    deductible: NonNegativeAmount
    excluded_drivers: list[str] = Field(default_factory=list)
    commercial_rideshare_endorsement: bool = False


class PolicyLookupRequest(BaseModel):
    context: RequestContext
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")
    policy_id: str = Field(..., pattern=r"^POL-\d+$")


class PolicyLookupResponse(BaseModel):
    request_id: str
    policy: PolicyRecord


# --- 2. Document Store (DMS) Contract ---
class ClaimDocument(BaseModel):
    doc_id: str
    claim_id: str
    doc_type: Literal["fnol", "repair_estimate", "police_report", "medical_intake", "tow_receipt", "telematics_log", "weather_log", "trip_log", "incident_log"]
    text: str
    created_at: datetime


class PolicyClause(BaseModel):
    clause_id: str = Field(..., pattern=r"^POL-[A-Z]+-\d+\.\d+$")
    title: str
    text: str


class DocumentRetrievalRequest(BaseModel):
    context: RequestContext
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")
    doc_types: Optional[list[str]] = None  # None means every document on this claim


class DocumentRetrievalResponse(BaseModel):
    request_id: str
    claim_id: str
    documents: list[ClaimDocument]

    @model_validator(mode="after")
    def only_this_claim(self):
        if any(d.claim_id != self.claim_id for d in self.documents):
            raise ValueError("response contains a document from another claim")
        return self


class ClauseSearchRequest(BaseModel):
    context: RequestContext
    query: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=20)


class ClauseSearchResponse(BaseModel):
    request_id: str
    clauses: list[PolicyClause]


# --- 3. Claims Management System (CMS) Read & Idempotent Write Contracts ---
class ClaimRecord(BaseModel):
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")
    policy_id: str
    loss_date: date
    estimated_repair_cost: NonNegativeAmount
    vehicle_acv: PositiveAmount
    total_loss_threshold_pct: ThresholdFraction = 0.75
    bodily_injury_claimed: bool = False


class ClaimReadRequest(BaseModel):
    context: RequestContext
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")


class ClaimReadResponse(BaseModel):
    request_id: str
    claim: ClaimRecord


def make_idempotency_key(claim: ClaimRecord, policy: PolicyRecord, documents: list[ClaimDocument]) -> str:
    """SHA-256 over the claim inputs only: no commit SHA and no model output.

    A retry, redeploy or re-run on unchanged inputs gives the same key, so the CMS
    answers DUPLICATE_IGNORED and keeps the first draft. A changed claim, policy or
    document gives a new key and a new draft.
    """
    inputs = {
        "claim": claim.model_dump(mode="json"),
        "policy": policy.model_dump(mode="json"),
        "documents": [d.model_dump(mode="json") for d in sorted(documents, key=lambda d: d.doc_id)],
    }
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CMSDecisionWriteRequest(BaseModel):
    context: RequestContext
    idempotency_key: str = Field(..., pattern=r"^[0-9a-f]{64}$", description="From make_idempotency_key()")
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")
    proposed_outcome: DecisionOutcome
    decided_by: DecidedBy
    requires_senior_approval: bool
    deterministic_net_payout: Optional[NonNegativeAmount]
    reasoning_summary: str
    cited_clause_ids: list[str]
    cited_doc_ids: list[str]
    requires_adjuster_confirmation: Literal[True] = True


class CMSDecisionWriteResponse(BaseModel):
    claim_id: str
    write_status: Literal["CREATED", "DUPLICATE_IGNORED"]
    recorded_at: datetime


class ConfirmationWriteRequest(BaseModel):
    """The adjuster's verdict, and the senior adjuster's second approval where required.

    Idempotent on (draft_idempotency_key, context.user_id): repeating it is ignored.
    """

    context: RequestContext
    claim_id: str = Field(..., pattern=r"^CLM-\d+$")
    draft_idempotency_key: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    confirmed_outcome: DecisionOutcome
    confirmed_net_payout: Optional[NonNegativeAmount] = None
    first_approver_id: Optional[str] = None  # set only on the second, senior approval

    @model_validator(mode="after")
    def second_approval_rules(self):
        if self.confirmed_outcome == DecisionOutcome.MANUAL_REVIEW:
            raise ValueError("an adjuster must confirm a real outcome")
        if self.confirmed_outcome == DecisionOutcome.APPROVE and self.confirmed_net_payout is None:
            raise ValueError("an approval needs a payout amount")
        if self.first_approver_id is not None:
            if self.context.role != "senior_adjuster":
                raise ValueError("the second approval needs a senior adjuster")
            if self.first_approver_id == self.context.user_id:
                raise ValueError("the second approver must be a different person")
        return self


class ConfirmationWriteResponse(BaseModel):
    claim_id: str
    status: Literal["FINAL", "AWAITING_SENIOR_APPROVAL", "DUPLICATE_IGNORED"]
    recorded_at: datetime


# --- 4. Co-Pilot Attributed Output Contract ---
class DeterministicComputationBlock(BaseModel):
    source: Literal["DETERMINISTIC_CODE"] = "DETERMINISTIC_CODE"
    policy_active_on_loss_date: bool
    repair_to_acv_ratio: float
    exceeds_total_loss_threshold: bool
    calculated_net_payout: Optional[float]
    cited_clause_ids: list[str] = Field(default_factory=list)  # clauses behind a code decision


# Typed output of each agent
class CoverageFinding(BaseModel):
    covered: bool
    reasoning: str
    cited_clause_ids: list[str] = Field(..., min_length=1)


class FraudFinding(BaseModel):
    suspected: bool
    inconsistencies: list[str] = Field(default_factory=list)
    cited_doc_ids: list[str] = Field(default_factory=list)
    instruction_doc_ids: list[str] = Field(default_factory=list)  # documents that try to give the reader orders

    @model_validator(mode="after")
    def suspicion_needs_evidence(self):
        if self.suspected and not (self.inconsistencies and self.cited_doc_ids):
            raise ValueError("suspected fraud must name the inconsistency and the documents")
        return self


class InjuryDamageFinding(BaseModel):
    injury_indicated: bool
    structural_damage_indicated: bool
    reasoning: str
    cited_doc_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def indication_needs_evidence(self):
        if (self.injury_indicated or self.structural_damage_indicated) and not self.cited_doc_ids:
            raise ValueError("an injury or structural damage finding must cite a document")
        return self


class VerificationResult(BaseModel):
    supported: bool
    unsupported_statements: list[str] = Field(default_factory=list)


class ModelJudgmentBlock(BaseModel):
    source: Literal["OPENAI_AGENT_MODEL"] = "OPENAI_AGENT_MODEL"
    proposed_outcome: DecisionOutcome
    confidence: Confidence
    reasoning: str
    cited_clause_ids: list[str] = Field(..., min_length=1)
    cited_doc_ids: list[str] = Field(..., min_length=1)
    narrative_inconsistencies_found: list[str] = Field(default_factory=list)


class AdjudicationResponse(BaseModel):
    claim_id: str
    final_outcome: DecisionOutcome
    decided_by: DecidedBy
    decision_reason: str
    deterministic_facts: DeterministicComputationBlock
    model_judgment: Optional[ModelJudgmentBlock] = None  # None when no model ran or it failed
    requires_senior_approval: bool
    adjuster_confirmation_required: Literal[True] = True
    # For the adjuster to read, whatever the outcome: from the input screen and the fraud agent.
    documents_with_instructions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def attribution_is_consistent(self):
        if self.decided_by == "DETERMINISTIC_CODE" and not self.deterministic_facts.cited_clause_ids:
            raise ValueError("a code decision must cite the clause it applied")
        if self.decided_by == "OPENAI_AGENT_MODEL":
            if self.model_judgment is None:
                raise ValueError("a model decision needs a model_judgment block")
            if self.model_judgment.proposed_outcome != self.final_outcome:
                raise ValueError("code changed the model's outcome, so decided_by cannot be the model")
        if self.decided_by == "DETERMINISTIC_FALLBACK":
            if self.model_judgment is not None:
                raise ValueError("a fallback decision cannot carry a model_judgment block")
            if self.final_outcome != DecisionOutcome.MANUAL_REVIEW:
                raise ValueError("a fallback can only ask for manual review")
        payout = self.deterministic_facts.calculated_net_payout
        if self.final_outcome == DecisionOutcome.APPROVE and payout is None:
            raise ValueError("an approval needs a payout amount")
        if self.requires_senior_approval != needs_senior_approval(self.final_outcome, payout):
            raise ValueError("requires_senior_approval does not match the approval limit")
        return self


# --- 5. Audit record: one per call, granted or denied. Holds no claim content. ---
class AuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    timestamp: datetime
    request_id: str
    user_id: str  # "anonymous" when there is no valid token
    role: Optional[Literal["adjuster", "senior_adjuster", "qa_lead"]] = None
    action: Literal["LOAD_PAGE", "LIST_CLAIMS", "READ_CLAIM", "ADJUDICATE", "CONFIRM", "SENIOR_APPROVE", "UNKNOWN_ROUTE"]
    resource: str = Field(..., min_length=1)  # for example claim:CLM-001
    result: Literal["GRANTED", "DENIED"]
    reason: Optional[Literal["NOT_ASSIGNED", "NO_VALID_TOKEN", "ROLE_NOT_PERMITTED"]] = None

    @model_validator(mode="after")
    def denial_needs_reason(self):
        if (self.result == "DENIED") != (self.reason is not None):
            raise ValueError("a denial needs a reason, and a grant must not have one")
        return self
