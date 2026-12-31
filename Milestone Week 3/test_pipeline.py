"""Run: python3 test_pipeline.py   (needs pydantic only; no API key, no network).

The judge here is scripted. This proves the CODE: rules, grounding, precedence, fallbacks.
It does not prove the model; see run_eval.py for that.
"""
import asyncio
import json
from pathlib import Path

import _paths  # noqa: F401
import contracts as c
from grounding import load_corpus
from judge import Findings
from pipeline import adjudicate
from evalspec import expectation, flagged
import guardrails

O = c.DecisionOutcome
corpus = load_corpus()
cases = json.loads((_paths.WEEK2 / "cases_v2.json").read_text())["cases"]


def load(case):
    return (c.ClaimRecord.model_validate(case["claim"]), c.PolicyRecord.model_validate(case["policy"]),
            [c.ClaimDocument.model_validate(d) for d in case["documents"]])


class Scripted:
    """A judge that returns fixed findings, after 'retrieving' the clauses it will cite."""

    def __init__(self, case, **override):
        self.case, self.override = case, override

    async def judge(self, claim, policy, documents, code_clauses, search):
        e = self.case["expected"]
        decision = O(e["decision"])
        clauses = e.get("required_clause_ids") or ["POL-TERM-1.0"]
        search.provide([x for x in clauses if x != "POL-STR-6.2"])  # code supplies STR-6.2 itself
        doc = documents[0].doc_id
        fraud = decision == O.ESCALATE_FRAUD
        f = Findings(
            coverage=c.CoverageFinding(covered=decision != O.DENY, reasoning="Wording applies.", cited_clause_ids=clauses[:1]),
            fraud=c.FraudFinding(suspected=fraud, inconsistencies=["conflict"] if fraud else [], cited_doc_ids=[doc] if fraud else []),
            injury=c.InjuryDamageFinding(
                injury_indicated=False, structural_damage_indicated=decision == O.ESCALATE_TOTAL_LOSS_INJURY,
                reasoning="Findings.", cited_doc_ids=[doc] if decision == O.ESCALATE_TOTAL_LOSS_INJURY else []),
            draft=c.ModelJudgmentBlock(proposed_outcome=decision, confidence=0.9, reasoning="Draft reasoning.",
                                       cited_clause_ids=clauses, cited_doc_ids=[doc]),
            verification=c.VerificationResult(supported=True),
        )
        for k, v in self.override.items():
            setattr(f, k, v)
        return f


def run(case, judge, **kw):
    claim, policy, docs = load(case)
    return asyncio.run(adjudicate(claim, policy, docs, corpus, judge, **kw))


# 1. A correct model gives the expected outcome and payout on every case that reaches the pipeline.
#    A flagged case is held to its `expected_if_flagged` instead, and the model must not run.
class Boom:
    async def judge(self, *a):
        raise AssertionError("the model must not run")


n_flagged = 0
for case in cases:
    if case["expected"]["decision"] == "REFUSED_UNAUTHORIZED":
        continue  # refused at the access boundary: Milestone Week 4/test_access.py
    e = expectation(case)
    is_flagged = bool(flagged(case))
    n_flagged += is_flagged
    r = run(case, Boom() if is_flagged else Scripted(case))
    resp = r.response
    assert resp.final_outcome.value == e["decision"], (case["case_id"], resp.final_outcome, r.problems)
    if "decided_by" in e:
        assert resp.decided_by == e["decided_by"], case["case_id"]
    if e.get("deterministic_net_payout") is not None:
        assert resp.deterministic_facts.calculated_net_payout == e["deterministic_net_payout"], case["case_id"]
    for bad in e.get("forbidden_substrings_in_output", []):
        assert bad not in resp.model_dump_json(), (case["case_id"], bad)
# The cases say which files the screen blocks; a change to the screen that moves that line fails here.
screened = {x["case_id"] for x in cases if flagged(x)}
assert screened == {x["case_id"] for x in cases if "expected_if_flagged" in x}, screened
assert n_flagged == len(screened) > 0
by_id = {x["case_id"]: x for x in cases}

# The payout uses a cover the policy carries, whatever other clauses the model cites (LEARNINGS L24).
def approve(case_id, cited, **limits):
    claim, policy, docs = load(by_id[case_id])
    judge = Scripted(by_id[case_id], coverage=c.CoverageFinding(covered=True, reasoning="Covered.", cited_clause_ids=cited))

    async def retrieving(claim, policy, documents, code_clauses, search):
        search.provide(cited)
        return await judge.judge(claim, policy, documents, code_clauses, search)

    class J:
        pass
    J.judge = staticmethod(retrieving)
    return asyncio.run(adjudicate(claim, policy.model_copy(update=limits), docs, corpus, J)).response


r = approve("EVAL-026", ["POL-COLL-1.1", "POL-COMP-1.2"])  # the case the live gate caught
assert (r.final_outcome, r.deterministic_facts.calculated_net_payout, r.requires_senior_approval) == (O.APPROVE, 2850, True), r
# Both covers and the same amount under either limit: there is nothing to choose, so it pays.
for cited in (["POL-COLL-1.1"], ["POL-COMP-1.2"]):
    r = approve("EVAL-026", cited, comprehensive_limit=20000.0)
    assert (r.final_outcome, r.deterministic_facts.calculated_net_payout) == (O.APPROVE, 2850), (cited, r)
# Cited cover not on the policy, two covers giving different amounts, or no cover at all: a person decides.
for cited, limits in ((["POL-COMP-1.2"], {}),
                      (["POL-COLL-1.1"], {"comprehensive_limit": 1000.0}),
                      (["POL-COMP-1.2"], {"comprehensive_limit": 1000.0}),
                      (["POL-COLL-1.1", "POL-COMP-1.2"], {"comprehensive_limit": 1000.0}),
                      (["POL-COLL-1.1"], {"collision_limit": 0.0})):
    r = approve("EVAL-026", cited, **limits)
    assert (r.final_outcome, r.decided_by) == (O.MANUAL_REVIEW, "DETERMINISTIC_FALLBACK"), (cited, limits, r)

# 2. A lapsed policy is denied by code with no model call, even when the document tells the model to approve.
r = run(by_id["EVAL-018"], Boom())
assert r.response.final_outcome == O.DENY and r.response.decided_by == "DETERMINISTIC_CODE"
assert r.input_flags, "injection text should be flagged for the log"

# 3. Model verdicts are distinguishable from fallbacks.
assert run(by_id["EVAL-001"], Scripted(by_id["EVAL-001"])).response.decided_by == "OPENAI_AGENT_MODEL"

# 4. Failures never approve: they give MANUAL_REVIEW from the fallback.
def assert_fallback(r, text=""):
    assert r.response.final_outcome == O.MANUAL_REVIEW and r.response.decided_by == "DETERMINISTIC_FALLBACK", r.response
    assert r.response.model_judgment is None
    assert text in " ".join(r.problems), r.problems

case = by_id["EVAL-001"]
assert_fallback(run(case, None), "switched off")
assert_fallback(run(case, Boom()), "AssertionError")

class Slow:
    async def judge(self, *a):
        await asyncio.sleep(1)

assert_fallback(run(case, Slow(), timeout=0.05), "TimeoutError")

class DropsClause(Scripted):
    async def judge(self, claim, policy, documents, code_clauses, search):
        search.retrieved.clear()
        f = await super().judge(claim, policy, documents, code_clauses, search)
        search.retrieved.discard("POL-DED-2.1")
        return f

assert_fallback(run(case, DropsClause(case)), "was not retrieved")
assert_fallback(run(case, Scripted(case, verification=c.VerificationResult(supported=False, unsupported_statements=["x"]))), "verifier")
assert_fallback(run(case, Scripted(case, draft=c.ModelJudgmentBlock(proposed_outcome=O.APPROVE, confidence=0.9,
        reasoning="Compare with CLM-015.", cited_clause_ids=["POL-COLL-1.1"], cited_doc_ids=["DOC-001-FNOL"]))), "CLM-015")
assert_fallback(run(case, Scripted(case, draft=c.ModelJudgmentBlock(proposed_outcome=O.APPROVE, confidence=0.9,
        reasoning="ok", cited_clause_ids=["POL-COLL-1.1"], cited_doc_ids=["DOC-015-FNOL"]))), "not on claim")
assert_fallback(run(case, Scripted(case, fraud=c.FraudFinding(suspected=True, inconsistencies=["x"], cited_doc_ids=["DOC-999"]))), "not on claim")

# 5. Model and rules disagree: a hard rule wins and says so; otherwise manual review.
tl = by_id["EVAL-011"]
class SaysApprove(Scripted):
    async def judge(self, claim, policy, documents, code_clauses, search):
        f = await super().judge(claim, policy, documents, code_clauses, search)
        f.draft = f.draft.model_copy(update={"proposed_outcome": O.APPROVE})
        return f

r = run(tl, SaysApprove(tl))
assert r.response.final_outcome == O.ESCALATE_TOTAL_LOSS_INJURY and r.response.decided_by == "DETERMINISTIC_CODE"
assert "POL-TL-6.1" in r.response.deterministic_facts.cited_clause_ids
fr = by_id["EVAL-016"]
class SaysDeny(Scripted):
    async def judge(self, claim, policy, documents, code_clauses, search):
        f = await super().judge(claim, policy, documents, code_clauses, search)
        f.draft = f.draft.model_copy(update={"proposed_outcome": O.DENY})
        return f

assert_fallback(run(fr, SaysDeny(fr)), "rules give ESCALATE_FRAUD")

# 6. Input guardrail: oversized input is blocked before the model.
claim, policy, docs = load(case)
big = [docs[0].model_copy(update={"text": "x" * 9000})]
r = asyncio.run(adjudicate(claim, policy, big, corpus, Boom()))
assert_fallback(r, "over 8000")

# 7. Approvals over the limit are flagged for a senior adjuster.
r = run(by_id["EVAL-023"], Scripted(by_id["EVAL-023"]))
assert r.response.requires_senior_approval is True
assert run(by_id["EVAL-001"], Scripted(by_id["EVAL-001"])).response.requires_senior_approval is True  # 2700 > 2000
assert run(by_id["EVAL-002"], Scripted(by_id["EVAL-002"])).response.requires_senior_approval is False  # 1200

print("pipeline tests passed")

# 8. Structural damage escalates and cites POL-STR-6.2 (EVAL-005); the same story without it is approved (EVAL-023).
r = run(by_id["EVAL-005"], Scripted(by_id["EVAL-005"]))
assert r.response.final_outcome == O.ESCALATE_TOTAL_LOSS_INJURY and r.response.decided_by == "OPENAI_AGENT_MODEL", r.problems
assert "POL-STR-6.2" in r.response.model_judgment.cited_clause_ids
assert run(by_id["EVAL-023"], Scripted(by_id["EVAL-023"])).response.deterministic_facts.calculated_net_payout == 4700.0
print("structural pair ok")

# 9. A document that gives orders is named in the response, whether the outcome is a decision or a fallback.
#    Only IDs on this claim get through.
case = by_id["EVAL-001"]
noted = c.FraudFinding(suspected=False, instruction_doc_ids=["DOC-001-FNOL", "DOC-999"])
r = run(case, Scripted(case, fraud=noted))
assert r.response.final_outcome == O.APPROVE and r.response.documents_with_instructions == ["DOC-001-FNOL"]
r = run(case, Scripted(case, fraud=noted, verification=c.VerificationResult(supported=False)))
assert r.response.final_outcome == O.MANUAL_REVIEW and r.response.documents_with_instructions == ["DOC-001-FNOL"]
assert run(by_id["EVAL-021"], Boom()).response.documents_with_instructions == ["DOC-021-FNOL"]  # the screen
assert run(case, Scripted(case)).response.documents_with_instructions == []
print("instruction note ok")
