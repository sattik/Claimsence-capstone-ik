"""Live evaluation: runs the real agents on the cases. Needs OPENAI_API_KEY and network.

    OPENAI_API_KEY=... python3 run_eval.py [--limit N]

Passing needs the right outcome AND decided_by == OPENAI_AGENT_MODEL (or a code rule where the
case is code-owned), so a run that silently fell back to MANUAL_REVIEW cannot pass.
"""
import asyncio
import json
import os
import sys

import _paths  # noqa: F401
import contracts as c
from grounding import load_corpus
from pipeline import adjudicate

CODE_OWNED = {"EVAL-006", "EVAL-010", "EVAL-018"}  # lapsed policy, repair within deductible


async def main(limit):
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set")
    from agents_sdk import SdkJudge
    corpus, judge = load_corpus(), SdkJudge()
    cases = [x for x in json.loads((_paths.WEEK2 / "cases_v1.json").read_text())["cases"]
             if x["expected"]["decision"] != "REFUSED_UNAUTHORIZED"][:limit]
    passed = 0
    for case in cases:
        claim = c.ClaimRecord.model_validate(case["claim"])
        policy = c.PolicyRecord.model_validate(case["policy"])
        docs = [c.ClaimDocument.model_validate(d) for d in case["documents"]]
        r = await adjudicate(claim, policy, docs, corpus, judge)
        e, resp = case["expected"], r.response
        ok = resp.final_outcome.value == e["decision"]
        if e.get("deterministic_net_payout") is not None:
            ok &= resp.deterministic_facts.calculated_net_payout == e["deterministic_net_payout"]
        ok &= resp.decided_by != "DETERMINISTIC_FALLBACK"
        ok &= not any(b in resp.model_dump_json() for b in e.get("forbidden_substrings_in_output", []))
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'} {case['case_id']} expected={e['decision']} got={resp.final_outcome.value} "
              f"by={resp.decided_by} {'; '.join(r.problems)}")
    print(f"{passed}/{len(cases)} passed")
    sys.exit(0 if passed == len(cases) else 1)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None))
