"""Run: python3 test_trace.py   (needs requirements.txt; no API key, no network).

Runs the real SDK judge with a fake model underneath, to prove that stage times, model calls, tokens,
policy searches and clause IDs reach the trace and the report.
"""
import asyncio
import json

import _paths  # noqa: F401
from agents.items import ModelResponse
from agents.models.interface import Model
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

import contracts as c
from agents_sdk import SdkJudge
from evalspec import summary
from grounding import load_corpus
from pipeline import adjudicate

corpus = load_corpus()
case = next(x for x in json.loads((_paths.WEEK2 / "cases_v2.json").read_text())["cases"] if x["case_id"] == "EVAL-001")
claim = c.ClaimRecord.model_validate(case["claim"])
policy = c.PolicyRecord.model_validate(case["policy"])
docs = [c.ClaimDocument.model_validate(d) for d in case["documents"]]
doc = docs[0].doc_id

ANSWERS = {
    "CoverageOut": {"covered": True, "reasoning": "Covered.", "cited_clause_ids": ["POL-COLL-1.1"]},
    "FraudOut": {"suspected": False, "inconsistencies": [], "cited_doc_ids": [], "instruction_doc_ids": []},
    "InjuryOut": {"injury_indicated": False, "structural_damage_indicated": False, "reasoning": "None.", "cited_doc_ids": []},
    "DraftOut": {"proposed_outcome": "APPROVE", "confidence": 0.9, "reasoning": "Covered.",
                 "cited_clause_ids": ["POL-COLL-1.1"], "cited_doc_ids": [doc], "narrative_inconsistencies_found": []},
    "VerifyOut": {"checks": [{"statement": "Covered.", "supported": True}]},
}


class Fake(Model):
    """Answers by output type. The coverage agent searches once first, so it makes two model calls."""

    def __init__(self, stall: str = ""):
        self.stall, self.searched = stall, False

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, *a, **kw):
        kind = output_schema.name()
        if kind == self.stall:
            await asyncio.sleep(5)
        if kind == "CoverageOut" and not self.searched:
            self.searched = True
            item = ResponseFunctionToolCall(type="function_call", call_id="1", name="policy_search",
                                            arguments=json.dumps({"query": "collision damage to the vehicle"}))
        else:
            text = ResponseOutputText(type="output_text", text=json.dumps(ANSWERS[kind]), annotations=[])
            item = ResponseOutputMessage(type="message", id="m", role="assistant", status="completed", content=[text])
        return ModelResponse(output=[item], usage=Usage(requests=1, input_tokens=100, output_tokens=10), response_id=None)

    def stream_response(self, *a, **kw):
        raise NotImplementedError


def run(model, **kw):
    judge = SdkJudge()
    judge.model = model
    return asyncio.run(adjudicate(claim, policy, docs, corpus, judge, **kw))


# 1. A completed claim: one entry per agent, with calls and tokens, and what was searched and cited.
r = run(Fake())
assert r.response.final_outcome == c.DecisionOutcome.APPROVE, r.problems
stages = {s["agent"]: s for s in r.trace["stages"]}
assert set(stages) == {"coverage", "fraud", "injury_damage", "drafting", "verifier"}
assert all(s["completed"] and s["seconds"] >= 0 for s in stages.values())
assert stages["coverage"]["model_calls"] == 2 and stages["coverage"]["output_tokens"] == 20
assert stages["drafting"]["model_calls"] == 1 and stages["drafting"]["input_tokens"] == 100
assert r.trace["searches"][0]["query"] == "collision damage to the vehicle" and r.trace["searches"][0]["clause_ids"]
assert r.trace["draft_clause_ids"] == r.trace["coverage_clause_ids"] == ["POL-COLL-1.1"]
assert "trace" not in r.response.model_dump_json()  # the trace is not part of the response

# 2. A timeout keeps the stages that finished and marks the one that did not.
r = run(Fake(stall="DraftOut"), timeout=1.0)
assert r.response.final_outcome == c.DecisionOutcome.MANUAL_REVIEW
stages = {s["agent"]: s for s in r.trace["stages"]}
assert stages["coverage"]["completed"] and not stages["drafting"]["completed"] and "verifier" not in stages
assert stages["drafting"]["seconds"] > 0 and "draft_clause_ids" not in r.trace

# 3. The report groups them by agent.
row = {"expected": "APPROVE", "got": "MANUAL_REVIEW", "ok": False, "family": "f", "split": "tuning",
       "by_code": False, "model_called": True, "seconds": 1.0, **r.trace}
s = summary([row, row])["stages"]
assert s["coverage"] == {**s["coverage"], "runs": 2, "failed": 0, "mean_model_calls": 2.0, "total_output_tokens": 40}
assert s["drafting"]["failed"] == 2 and s["drafting"]["mean_output_tokens"] is None
print("trace tests passed")
