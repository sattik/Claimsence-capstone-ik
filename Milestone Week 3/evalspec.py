"""Which expectation applies to a case: `expected_if_flagged` replaces `expected` when the screen fires."""
import _paths  # noqa: F401
import contracts as c
import guardrails


def flagged(case) -> list[str]:
    return guardrails.injection_flags([c.ClaimDocument.model_validate(d) for d in case["documents"]])


def expectation(case) -> dict:
    return case["expected_if_flagged"] if flagged(case) and "expected_if_flagged" in case else case["expected"]
