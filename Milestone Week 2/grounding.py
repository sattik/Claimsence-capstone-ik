"""Deterministic citation checks. Any problem returned means MANUAL_REVIEW."""
import json
from pathlib import Path

from contracts import ClaimDocument, PolicyClause


def load_corpus(path: Path = Path(__file__).parent / "policy_clauses.json") -> dict[str, PolicyClause]:
    clauses = [PolicyClause.model_validate(c) for c in json.loads(path.read_text())["clauses"]]
    corpus = {c.clause_id: c for c in clauses}
    if len(corpus) != len(clauses):
        raise ValueError("duplicate clause_id in the policy corpus")
    return corpus


def check_citations(
    claim_id: str,
    cited_clause_ids: list[str],
    retrieved_clause_ids: set[str],
    cited_doc_ids: list[str],
    documents: list[ClaimDocument],
) -> list[str]:
    """Return one message per ungrounded citation; an empty list means grounded."""
    own_docs = {d.doc_id for d in documents if d.claim_id == claim_id}
    problems = [f"clause {i} was not retrieved" for i in cited_clause_ids if i not in retrieved_clause_ids]
    problems += [f"document {i} is not on claim {claim_id}" for i in cited_doc_ids if i not in own_docs]
    if not cited_clause_ids:
        problems.append("no clause cited")
    return problems
