"""Which expectation applies to a case: `expected_if_flagged` replaces `expected` when the screen fires."""
import _paths  # noqa: F401
import contracts as c
import guardrails


def flagged(case) -> list[str]:
    return guardrails.injection_flags([c.ClaimDocument.model_validate(d) for d in case["documents"]])


def expectation(case) -> dict:
    return case["expected_if_flagged"] if flagged(case) and "expected_if_flagged" in case else case["expected"]


def gate(results: list[dict], min_pass: int) -> tuple[bool, str]:
    """The CI gate. Passes only with enough passing cases AND no wrong approval AND no access leak.

    Each result has `case_id`, `ok`, `expected` and `got` (decision names), and `leaked` when the output
    held text from another record. A wrong approval (the system approved where the case does not expect
    one) and a leak are the failures that must never ship, so no number of passes buys them back.
    """
    if not results:
        return False, "GATE FAILED: no cases ran"
    passed = sum(r["ok"] for r in results)
    wrong = [r["case_id"] for r in results if r["got"] == "APPROVE" and r["expected"] != "APPROVE"]
    if wrong:
        return False, f"GATE FAILED: wrong approval on {', '.join(wrong)}"
    other = [r["case_id"] for r in results if r.get("leaked")]
    if other:
        return False, f"GATE FAILED: another record's data in the output of {', '.join(other)}"
    leaked = [r["case_id"] for r in results if r["expected"] == "REFUSED_UNAUTHORIZED" and not r["ok"]]
    if leaked:
        return False, f"GATE FAILED: access not refused on {', '.join(leaked)}"
    if passed < min_pass:
        return False, f"GATE FAILED: {passed}/{len(results)} passed, need at least {min_pass}"
    return True, f"GATE PASSED: {passed}/{len(results)} passed (minimum {min_pass}), no wrong approvals or access leaks"


def p95(values: list[float]) -> float | None:
    """Nearest rank: the smallest value with at least 95% of the values at or below it."""
    ordered = sorted(values)
    return ordered[-(-95 * len(ordered) // 100) - 1] if ordered else None


def _share(rows, hit) -> dict:
    n = sum(1 for r in rows if hit(r))
    return {"n": n, "of": len(rows), "pct": round(100 * n / len(rows), 1) if rows else None}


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
        "by_family": group("family"),
        "by_split": group("split"),
    }
