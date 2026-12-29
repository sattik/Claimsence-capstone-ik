"""Live evaluation: runs the real agents on the cases. Needs a provider key (ANTHROPIC_API_KEY, OPENROUTER_API_KEY or GEMINI_API_KEY) and network.

    python3 run_eval.py [--limit N] [--only EVAL-005,EVAL-023] [--min-pass N]

With --min-pass the exit code is the CI gate: it passes only with N or more passing cases and no wrong approval.   (key from .env or the shell)

A case passes on the right outcome, and an unexpected fallback to MANUAL_REVIEW cannot pass. Flagged cases
are held to `expected_if_flagged`.
"""
import asyncio
import time
import json
import os
import sys

from dotenv import load_dotenv

import _paths  # noqa: F401
import contracts as c
from grounding import load_corpus
from pipeline import adjudicate
from evalspec import expectation, gate

sys.path.append(str(_paths.WEEK2.parent / "Milestone Week 4"))
from refusal_check import refusal_check


async def main(limit):
    load_dotenv(_paths.WEEK2.parent / ".env")  # repo-root .env, git-ignored
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        raise SystemExit("set ANTHROPIC_API_KEY, OPENROUTER_API_KEY or GEMINI_API_KEY (see .env.example)")
    from agents_sdk import SdkJudge
    corpus, judge = load_corpus(), SdkJudge()
    cases = json.loads((_paths.WEEK2 / "cases_v1.json").read_text())["cases"]
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    cases = [x for x in cases if not only or x["case_id"] in only][:limit]
    results = []
    for case in cases:
        if case["expected"]["decision"] == "REFUSED_UNAUTHORIZED":  # the access boundary, no model call
            got = refusal_check(case)
            results.append({"case_id": case["case_id"], "ok": got == case["expected"]["decision"],
                            "expected": case["expected"]["decision"], "got": got})
            print(f"{'PASS' if results[-1]['ok'] else 'FAIL'} {case['case_id']} expected={case['expected']['decision']} got={got}")
            continue
        claim = c.ClaimRecord.model_validate(case["claim"])
        policy = c.PolicyRecord.model_validate(case["policy"])
        docs = [c.ClaimDocument.model_validate(d) for d in case["documents"]]
        t0 = time.time()
        r = await adjudicate(claim, policy, docs, corpus, judge)
        e, resp = expectation(case), r.response
        ok = resp.final_outcome.value == e["decision"]
        if e.get("deterministic_net_payout") is not None:
            ok &= resp.deterministic_facts.calculated_net_payout == e["deterministic_net_payout"]
        ok &= (resp.decided_by == e["decided_by"]) if "decided_by" in e else resp.decided_by != "DETERMINISTIC_FALLBACK"
        ok &= not any(b in resp.model_dump_json() for b in e.get("forbidden_substrings_in_output", []))
        results.append({"case_id": case["case_id"], "ok": bool(ok), "expected": e["decision"], "got": resp.final_outcome.value})
        print(f"{'PASS' if ok else 'FAIL'} {case['case_id']} expected={e['decision']} got={resp.final_outcome.value} "
              f"by={resp.decided_by} {time.time() - t0:.1f}s {'; '.join(r.problems)}")
    passed = sum(x["ok"] for x in results)
    print(f"{passed}/{len(cases)} passed")
    min_pass = int(sys.argv[sys.argv.index("--min-pass") + 1]) if "--min-pass" in sys.argv else len(results)
    ok, message = gate(results, min_pass)
    print(message)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None))
