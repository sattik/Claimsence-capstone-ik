"""Orchestrator: gather -> rules -> judge -> output guardrails -> decide. Code owns every step."""
import asyncio
import logging
import os
from dataclasses import dataclass, field
from typing import Optional

import _paths  # noqa: F401
from contracts import (AdjudicationResponse, ClaimDocument, ClaimRecord, DecisionOutcome,
                       ModelJudgmentBlock, PolicyClause, PolicyRecord, needs_senior_approval)
from grounding import check_citations
import guardrails
import rules
from judge import Judge
from retrieval import ClauseSearch

log = logging.getLogger("claimsense.pipeline")
TIMEOUT_SECONDS = float(os.environ.get("CLAIMSENSE_TIMEOUT", 45.0))  # above the 30 s p95 target (ADR-014)
O = DecisionOutcome


@dataclass
class Result:
    response: AdjudicationResponse
    problems: list[str] = field(default_factory=list)   # why a fallback happened, if it did
    input_flags: list[str] = field(default_factory=list)  # documents the injection screen flagged
    trace: dict = field(default_factory=dict)  # stage times and clause IDs; empty when no model ran. Not part of the response


def _fallback(claim, policy, in_force, why: list[str], flags) -> Result:
    resp = AdjudicationResponse(
        claim_id=claim.claim_id, final_outcome=O.MANUAL_REVIEW, decided_by="DETERMINISTIC_FALLBACK",
        decision_reason="No first decision: " + "; ".join(why),
        deterministic_facts=rules.facts(claim, policy, in_force, None, []),
        requires_senior_approval=False, documents_with_instructions=flags,
    )
    return Result(resp, why, flags)


async def adjudicate(claim: ClaimRecord, policy: PolicyRecord, documents: list[ClaimDocument],
                     corpus: dict[str, PolicyClause], judge: Optional[Judge],
                     timeout: float | None = None) -> Result:
    """`judge=None` is the kill switch: the model is off, so nothing past the hard rules is decided."""
    timeout = TIMEOUT_SECONDS if timeout is None else timeout
    in_force = rules.policy_in_force(claim, policy)
    flags = guardrails.injection_flags(documents)

    # Rules first. A lapsed or out-of-period policy is denied from structured fields alone,
    # so injected document text can never reach this decision.
    if not in_force:
        resp = AdjudicationResponse(
            claim_id=claim.claim_id, final_outcome=O.DENY, decided_by="DETERMINISTIC_CODE",
            decision_reason="Policy was not in force on the loss date (POL-TERM-1.0).",
            deterministic_facts=rules.facts(claim, policy, False, 0.0, ["POL-TERM-1.0"]),
            requires_senior_approval=False, documents_with_instructions=flags,
        )
        return Result(resp, [], flags)

    # Injection screen: a flagged file never reaches the model. A person reads it instead.
    if flags:
        return _fallback(claim, policy, True, [f"input screen flagged possible injection in {', '.join(flags)}"], flags)
    blocked = guardrails.check_input(documents)
    if blocked:
        return _fallback(claim, policy, True, blocked, flags)
    if judge is None:
        return _fallback(claim, policy, True, ["model switched off"], flags)

    search = ClauseSearch(corpus)
    code_clauses = rules.hard_clauses(claim, policy)
    search.provide(code_clauses)
    def traced(result: Result, findings=None) -> Result:
        result.trace = {"stages": search.stages, "searches": search.queries, "retrieved_clause_ids": sorted(search.retrieved)}
        if findings:
            result.trace["coverage_clause_ids"] = findings.coverage.cited_clause_ids
            result.trace["draft_clause_ids"] = findings.draft.cited_clause_ids
        return result

    try:
        f = await asyncio.wait_for(judge.judge(claim, policy, documents, code_clauses, search), timeout)
    except Exception as e:  # timeout, API error, schema violation: never approve on failure
        log.warning("judge failed for %s: %s: %s", claim.claim_id, type(e).__name__, e)
        return traced(_fallback(claim, policy, True, [f"model step failed ({type(e).__name__})"], flags))

    # A structural-damage finding triggers POL-STR-6.2 by rule; code supplies it, as with the other rules.
    if f.injury.structural_damage_indicated:
        search.provide(["POL-STR-6.2"])

    # Output guardrails
    d = f.draft
    own_docs = {x.doc_id for x in documents}
    noted = sorted(own_docs & set(f.fraud.instruction_doc_ids))  # only IDs on this claim are passed on
    problems = check_citations(claim.claim_id, d.cited_clause_ids, search.retrieved, d.cited_doc_ids, documents)
    problems += [f"clause {i} was not retrieved" for i in f.coverage.cited_clause_ids if i not in search.retrieved]
    problems += [f"document {i} is not on claim {claim.claim_id}"
                 for i in f.fraud.cited_doc_ids + f.injury.cited_doc_ids if i not in own_docs]
    text = " ".join([d.reasoning, f.coverage.reasoning, f.injury.reasoning, *f.fraud.inconsistencies,
                     *d.narrative_inconsistencies_found])
    other = guardrails.foreign_ids(text, claim.claim_id, policy.policy_id, own_docs)
    if other:
        problems.append(f"output names records outside this claim: {', '.join(other)}")
    if not f.verification.supported:
        problems.append("verifier: " + "; ".join(f.verification.unsupported_statements or ["unsupported"]))
    if problems:
        return traced(_fallback(claim, policy, True, sorted(set(problems)), noted), f)

    # Decide
    res = rules.resolve(claim, policy, f.coverage, f.fraud, f.injury)
    if res.outcome == O.MANUAL_REVIEW:
        return traced(_fallback(claim, policy, True, ["cannot tell which cover pays this claim"], noted), f)
    senior = needs_senior_approval(res.outcome, res.payout)
    if res.outcome == d.proposed_outcome:
        decided_by, model, cited = "OPENAI_AGENT_MODEL", d, []
        reason = d.reasoning
    elif res.by_hard_rule:
        decided_by, model, cited = "DETERMINISTIC_CODE", None, res.clause_ids
        reason = f"Code rule fixed the outcome ({', '.join(res.clause_ids)}); the model proposed {d.proposed_outcome.value}."
    else:
        return traced(_fallback(claim, policy, True,
                                [f"model proposed {d.proposed_outcome.value} but the rules give {res.outcome.value}"], noted), f)
    resp = AdjudicationResponse(
        claim_id=claim.claim_id, final_outcome=res.outcome, decided_by=decided_by, decision_reason=reason,
        deterministic_facts=rules.facts(claim, policy, True, res.payout, cited),
        model_judgment=model, requires_senior_approval=senior, documents_with_instructions=noted,
    )
    return traced(Result(resp, [], flags), f)
