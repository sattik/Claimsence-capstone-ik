"""Run from this folder: python3 test_grounding.py"""
import json
from pathlib import Path

from pydantic import ValidationError

import contracts as c
from grounding import check_citations, load_corpus

corpus = load_corpus()
cases = json.loads((Path(__file__).parent / "cases_v1.json").read_text())["cases"]
for case in cases:
    missing = set(case["expected"].get("required_clause_ids") or []) - set(corpus)
    assert not missing, (case["case_id"], missing)

docs = [c.ClaimDocument.model_validate(d) for d in cases[0]["documents"]]
good = ("CLM-001", ["POL-COLL-1.1"], {"POL-COLL-1.1"}, [docs[0].doc_id], docs)
assert check_citations(*good) == []
assert check_citations("CLM-001", ["POL-COLL-9.9"], {"POL-COLL-1.1"}, [docs[0].doc_id], docs)
assert check_citations("CLM-001", ["POL-COLL-1.1"], {"POL-COLL-1.1"}, ["DOC-015-FNOL"], docs)
assert check_citations("CLM-002", ["POL-COLL-1.1"], {"POL-COLL-1.1"}, [docs[0].doc_id], docs)
assert check_citations("CLM-001", [], set(), [], docs)


def rejected(model, **kwargs):
    try:
        model(**kwargs)
    except ValidationError:
        return
    raise AssertionError(f"{model.__name__} accepted {kwargs}")


rejected(c.InjuryDamageFinding, injury_indicated=True, structural_damage_indicated=False, reasoning="x")
rejected(c.ModelJudgmentBlock, proposed_outcome="APPROVE", confidence=0.9, reasoning="x",
         cited_clause_ids=[], cited_doc_ids=["d"])

audit = dict(event_id="e", timestamp="2026-12-10T10:00:00Z", request_id="r", user_id="ADJ-999",
             role="adjuster", action="READ_CLAIM", resource="claim:CLM-020")
c.AuditRecord(result="DENIED", reason="NOT_ASSIGNED", **audit)
rejected(c.AuditRecord, result="DENIED", **audit)
rejected(c.AuditRecord, result="GRANTED", claim_text="secret", **audit)

print(f"OK: {len(corpus)} clauses; every clause cited by the cases exists")
