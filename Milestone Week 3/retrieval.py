"""Policy search: keyword retrieval over the clause corpus. Records what was returned."""
import re

import _paths  # noqa: F401
from contracts import PolicyClause

MAX_SEARCHES = 3  # architecture: at most 3 searches per claim
_STOP = {"the", "a", "an", "of", "to", "is", "in", "for", "and", "or", "on", "by", "was", "be", "that", "this", "with", "while", "we"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 2}


class ClauseSearch:
    """One instance per claim. `retrieved` is the set of clause IDs a model may cite."""

    def __init__(self, corpus: dict[str, PolicyClause]):
        self.corpus = corpus
        self.retrieved: set[str] = set()
        self.calls = 0
        self.queries: list[dict] = []  # what was asked and returned, for the trace
        self.stages: list[dict] = []   # one entry per agent run, filled by the judge

    def search(self, query: str, top_k: int = 5) -> list[PolicyClause]:
        if self.calls >= MAX_SEARCHES:
            raise RuntimeError("policy search limit reached")
        self.calls += 1
        q = _tokens(query)
        scored = []
        for c in self.corpus.values():
            overlap = len(q & _tokens(f"{c.title} {c.text}"))
            if overlap:
                scored.append((overlap, c.clause_id, c))
        scored.sort(key=lambda s: (-s[0], s[1]))
        hits = [c for _, _, c in scored[: max(1, min(top_k, 20))]]
        self.retrieved.update(c.clause_id for c in hits)
        self.queries.append({"query": query, "clause_ids": [c.clause_id for c in hits]})
        return hits

    def provide(self, clause_ids: list[str]) -> None:
        """Mark clauses that code itself supplied to the model (for example a rule it applied)."""
        self.retrieved.update(i for i in clause_ids if i in self.corpus)
