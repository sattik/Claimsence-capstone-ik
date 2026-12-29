"""Who may do what. Decided from the user table and workflow state only: no claim data is read here."""
from typing import Optional

from auth import User


def refusal(user: User, action: str, claim_id: str, awaiting_senior: bool) -> Optional[str]:
    """None when allowed, otherwise the audit reason.

    `awaiting_senior` is true when this claim is waiting for a second approval, or this user gave it.
    """
    if user.role == "adjuster":
        if action == "SENIOR_APPROVE":
            return "ROLE_NOT_PERMITTED"
        return None if claim_id in user.assigned_claims else "NOT_ASSIGNED"
    if user.role == "senior_adjuster":
        if action not in ("READ_CLAIM", "SENIOR_APPROVE"):
            return "ROLE_NOT_PERMITTED"
        return None if awaiting_senior else "NOT_ASSIGNED"
    if user.role == "qa_lead":
        return None if action == "READ_CLAIM" else "ROLE_NOT_PERMITTED"
    return "ROLE_NOT_PERMITTED"
