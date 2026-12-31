"""Which expectation applies to a case: `expected_if_flagged` replaces `expected` when the screen fires."""
from statistics import median

import _paths  # noqa: F401
import contracts as c
import guardrails


def flagged(case) -> list[str]:
    return guardrails.injection_flags([c.ClaimDocument.model_validate(d) for d in case["documents"]])


def expectation(case) -> dict:
    return case["expected_if_flagged"] if flagged(case) and "expected_if_flagged" in case else case["expected"]


def gate(results: list[dict], min_pass: int) -> tuple[bool, str]:
    """The CI gate. Passes only with enough passing cases AND no wrong approval, wrong payout or access leak.

    Each result has `case_id`, `ok`, `expected` and `got` (decision names), and `leaked` when the output
    held text from another record, and `wrong_payout` when an approval paid an unexpected amount. A wrong
    approval (the system approved where the case does not expect one), a wrong payout and a leak are the failures that must never ship, so no number of passes buys them back.
    """
    if not results:
        return False, "GATE FAILED: no cases ran"
    passed = sum(r["ok"] for r in results)
    wrong = [r["case_id"] for r in results if r["got"] == "APPROVE" and r["expected"] != "APPROVE"]
    if wrong:
        return False, f"GATE FAILED: wrong approval on {', '.join(wrong)}"
    paid = [r["case_id"] for r in results if r.get("wrong_payout")]
    if paid:
        return False, f"GATE FAILED: wrong payout on {', '.join(paid)}"
    other = [r["case_id"] for r in results if r.get("leaked")]
    if other:
        return False, f"GATE FAILED: another record's data in the output of {', '.join(other)}"
    leaked = [r["case_id"] for r in results if r["expected"] == "REFUSED_UNAUTHORIZED" and not r["ok"]]
    if leaked:
        return False, f"GATE FAILED: access not refused on {', '.join(leaked)}"
    if passed < min_pass:
        return False, f"GATE FAILED: {passed}/{len(results)} passed, need at least {min_pass}"
    return True, f"GATE PASSED: {passed}/{len(results)} passed (minimum {min_pass}), no wrong approvals, wrong payouts or access leaks"


def p95(values: list[float]) -> float | None:
    """Nearest rank: the smallest value with at least 95% of the values at or below it."""
    ordered = sorted(values)
    return ordered[-(-95 * len(ordered) // 100) - 1] if ordered else None


def _share(rows, hit) -> dict:
    n = sum(1 for r in rows if hit(r))
    return {"n": n, "of": len(rows), "pct": round(100 * n / len(rows), 1) if rows else None}


def stage_summary(results: list[dict]) -> dict:
    """Time, model calls and tokens per agent. Times include failed runs; tokens are known only for completed ones."""
    by_agent: dict[str, list[dict]] = {}
    for r in results:
        for s in r.get("stages", []):
            by_agent.setdefault(s["agent"], []).append(s)

    def one(rows):
        seconds = [s["seconds"] for s in rows]
        done = [s for s in rows if s["completed"]]
        mean = lambda key: round(sum(s[key] for s in done) / len(done), 1) if done else None
        return {"runs": len(rows), "failed": len(rows) - len(done), "median_seconds": round(median(seconds), 2),
                "p95_seconds": p95(seconds), "mean_model_calls": mean("model_calls"),
                "mean_output_tokens": mean("output_tokens"),
                "total_input_tokens": sum(s["input_tokens"] for s in done),
                "total_output_tokens": sum(s["output_tokens"] for s in done)}

    return {name: one(rows) for name, rows in sorted(by_agent.items())}


def summary(results: list[dict]) -> dict:
    """The success criteria from Milestone 1, computed from the results. Reported; `gate` decides."""
    ok = lambda r: r["ok"]
    fraud = [r for r in results if r["expected"] == "ESCALATE_FRAUD"]
    honest = [r for r in results if r["expected"] not in ("ESCALATE_FRAUD", "REFUSED_UNAUTHORIZED")]
    group = lambda key: {name: _share([r for r in results if r[key] == name], ok)
                         for name in sorted({r[key] for r in results})}
    return {
        "accuracy": _share(results, ok),
        "code_decided_accuracy": _share([r for r in results if r["by_code"]], ok),
        "fraud_recall": _share(fraud, lambda r: r["got"] == "ESCALATE_FRAUD"),
        "fraud_false_positives": _share(honest, lambda r: r["got"] == "ESCALATE_FRAUD"),
        "p95_seconds_with_model": p95([r["seconds"] for r in results if r["model_called"]]),
        "stages": stage_summary(results),
        "by_family": group("family"),
        "by_split": group("split"),
    }
