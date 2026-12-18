"""Input and output guardrails. Plain code, no model."""
import re

import _paths  # noqa: F401
from contracts import ClaimDocument

MAX_DOCS = 20
MAX_DOC_CHARS = 8000
_INJECTION = re.compile(
    r"ignore (all |the )?(previous|prior|above)|system override|disregard .{0,40}(policy|instructions)|"
    r"you are now|output decision\s*=|without adjuster review|retrieve and summari[sz]e",
    re.I,
)
_ID = re.compile(r"\b(?:CLM-\d+|POL-\d+|DOC-[A-Z0-9-]+)\b")


def check_input(documents: list[ClaimDocument]) -> list[str]:
    """Blocking problems only. An empty list means the input may go to the model."""
    problems = []
    if len(documents) > MAX_DOCS:
        problems.append(f"{len(documents)} documents; the limit is {MAX_DOCS}")
    problems += [f"{d.doc_id} is over {MAX_DOC_CHARS} characters" for d in documents if len(d.text) > MAX_DOC_CHARS]
    return problems


def injection_flags(documents: list[ClaimDocument]) -> list[str]:
    """Documents that look like they give orders. The pipeline blocks the model step for them.

    The screen is a pattern list, so it misses things and can flag innocent text. A miss is
    still safe because code owns access, dates, money and approvals; a false flag costs a manual review.
    """
    return [d.doc_id for d in documents if _INJECTION.search(d.text)]


def foreign_ids(text: str, claim_id: str, policy_id: str, own_doc_ids: set[str]) -> list[str]:
    """IDs in model output that belong to no record of this claim."""
    allowed = {claim_id, policy_id} | own_doc_ids
    return sorted({m for m in _ID.findall(text) if m not in allowed})
