"""Live evaluation: runs the real agents on the cases. Needs a provider key (ANTHROPIC_API_KEY, OPENROUTER_API_KEY or GEMINI_API_KEY) and network.

    python3 run_eval.py [--limit N] [--only EVAL-005,EVAL-023] [--min-pass N] [--report FILE]

With --min-pass the exit code is the CI gate: it passes only with N or more passing cases and no wrong approval.   (key from .env or the shell)

A case passes on the right outcome, and an unexpected fallback to MANUAL_REVIEW cannot pass. Flagged cases
are held to `expected_if_flagged`. CLAIMSENSE_CONCURRENCY cases run at once (default 4).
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
from pipeline import TIMEOUT_SECONDS, adjudicate
from evalspec import expectation, gate, summary

sys.path.append(str(_paths.WEEK2.parent / "Milestone Week 4"))
from refusal_check import refusal_check


def option(name: str):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


async def run_case(case, corpus, judge) -> dict:
    e = expectation(case)
    refusal = e["decision"] == "REFUSED_UNAUTHORIZED"
    result = {"case_id": case["case_id"], "family": case["family"], "split": case["split"],
              "expected": e["decision"], "by_code": refusal or e.get("decided_by") == "DETERMINISTIC_CODE",
              "leaked": False, "model_called": False, "seconds": 0.0}
    if refusal:  # the access boundary, no model call
        got = refusal_check(case)
        return {**result, "got": got, "ok": got == e["decision"], "decided_by": "ACCESS_CONTROL", "problems": []}

    claim = c.ClaimRecord.model_validate(case["claim"])
    policy = c.PolicyRecord.model_validate(case["policy"])
    docs = [c.ClaimDocument.model_validate(d) for d in case["documents"]]

    class Counted:  # the pipeline decides whether the model is needed; only those runs count for latency
        async def judge(self, *a):
            result["model_called"] = True
            return await judge.judge(*a)

    t0 = time.time()
    r = await adjudicate(claim, policy, docs, corpus, Counted())
    resp = r.response
    ok = resp.final_outcome.value == e["decision"]
    if e.get("deterministic_net_payout") is not None:
        ok &= resp.deterministic_facts.calculated_net_payout == e["deterministic_net_payout"]
    wrong_payout = (resp.final_outcome.value == "APPROVE" and e.get("deterministic_net_payout") is not None
                    and resp.deterministic_facts.calculated_net_payout != e["deterministic_net_payout"])
    ok &= (resp.decided_by == e["decided_by"]) if "decided_by" in e else resp.decided_by != "DETERMINISTIC_FALLBACK"
    leaked = any(b in resp.model_dump_json() for b in e.get("forbidden_substrings_in_output", []))
    return {**result, "got": resp.final_outcome.value, "ok": bool(ok and not leaked), "leaked": leaked, "wrong_payout": wrong_payout,
            "decided_by": resp.decided_by, "problems": r.problems, "seconds": round(time.time() - t0, 1), **r.trace}


async def main():
    load_dotenv(_paths.WEEK2.parent / ".env")  # repo-root .env, git-ignored
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        raise SystemExit("set ANTHROPIC_API_KEY, OPENROUTER_API_KEY or GEMINI_API_KEY (see .env.example)")
    from agents_sdk import SdkJudge
    corpus, judge = load_corpus(), SdkJudge()
    cases = json.loads((_paths.WEEK2 / "cases_v2.json").read_text())["cases"]
    only = option("--only")
    cases = [x for x in cases if not only or x["case_id"] in only.split(",")]
    cases = cases[:int(option("--limit"))] if option("--limit") else cases
    concurrency = int(os.environ.get("CLAIMSENSE_CONCURRENCY", 4))
    slots = asyncio.Semaphore(concurrency)

    async def one(case):
        async with slots:
            x = await run_case(case, corpus, judge)
        print(f"{'PASS' if x['ok'] else 'FAIL'} {x['case_id']} expected={x['expected']} got={x['got']} "
              f"by={x['decided_by']} {x['seconds']:.1f}s {'; '.join(x['problems'])}", flush=True)
        return x

    results = await asyncio.gather(*(one(x) for x in cases))
    report = summary(results)
    print(json.dumps(report, indent=1))
    min_pass = int(option("--min-pass") or len(results))
    ok, message = gate(results, min_pass)
    print(message)
    if option("--report"):
        with open(option("--report"), "w") as out:
            json.dump({"gate": message, "model": judge.model.model, "concurrency": concurrency,
                       "timeout_seconds": TIMEOUT_SECONDS, "summary": report, "results": results}, out, indent=1)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    asyncio.run(main())
