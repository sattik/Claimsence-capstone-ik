"""Run: python3 test_retrieval.py"""
import _paths  # noqa: F401
from grounding import load_corpus
from retrieval import ClauseSearch

s = ClauseSearch(load_corpus())
hits = s.search("rideshare passenger app fee")
assert hits[0].clause_id == "POL-EXCL-5.1", [h.clause_id for h in hits]
assert s.search("deer animal impact")[0].clause_id == "POL-COMP-1.3"
assert s.search("racing timed track")[0].clause_id == "POL-EXCL-5.4"
assert s.retrieved >= {"POL-EXCL-5.1", "POL-COMP-1.3", "POL-EXCL-5.4"}
try:
    s.search("fourth")
    raise SystemExit("limit not enforced")
except RuntimeError:
    pass
assert ClauseSearch(load_corpus()).search("zzzz qqqq") == []
print("retrieval tests passed")
