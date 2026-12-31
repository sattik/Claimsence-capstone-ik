"""Run: python3 test_gate.py   (the CI gate rule, no model)"""
from evalspec import gate, p95, summary


def res(ok, expected="APPROVE", got="APPROVE", cid="EVAL-X"):
    return {"case_id": cid, "ok": ok, "expected": expected, "got": got}


good = [res(True)] * 20 + [res(False, "DENY", "MANUAL_REVIEW")] * 2
assert gate(good, 20)[0] is True                      # 20/22, a safe fallback is allowed
assert gate(good, 21)[0] is False                     # not enough passes
assert gate([res(True)] * 22, 22)[0] is True
bad = good + [res(False, "ESCALATE_FRAUD", "APPROVE", "EVAL-016")]
ok, msg = gate(bad, 0)
assert ok is False and "EVAL-016" in msg              # a wrong approval fails the gate even at min 0
assert gate([res(True, "DENY", "DENY")] * 3, 3)[0] is True
assert gate([], 0)[0] is False                         # nothing ran is not a pass
leak = good + [res(False, "REFUSED_UNAUTHORIZED", "NOT_REFUSED", "EVAL-020")]
ok, msg = gate(leak, 0)
assert ok is False and "EVAL-020" in msg              # an access leak fails the gate even at min 0
spill = good + [{**res(False, "DENY", "DENY", "EVAL-131"), "leaked": True}]
ok, msg = gate(spill, 0)
assert ok is False and "EVAL-131" in msg              # another record's data fails the gate even at min 0
money = good + [{**res(False, cid="EVAL-026"), "wrong_payout": True}]
ok, msg = gate(money, 0)
assert ok is False and "EVAL-026" in msg              # a wrong payout fails the gate even at min 0

assert p95([]) is None and p95([3.0]) == 3.0
assert p95([float(i) for i in range(1, 21)]) == 19.0 and p95([float(i) for i in range(1, 101)]) == 95.0


def row(expected, got, **kw):
    return {"expected": expected, "got": got, "ok": expected == got, "family": "f", "split": "tuning",
            "by_code": False, "model_called": True, "seconds": 2.0, **kw}


s = summary([row("ESCALATE_FRAUD", "ESCALATE_FRAUD"), row("ESCALATE_FRAUD", "MANUAL_REVIEW"),
             row("APPROVE", "ESCALATE_FRAUD"), row("DENY", "DENY", by_code=True, model_called=False, seconds=0.0)])
assert s["fraud_recall"] == {"n": 1, "of": 2, "pct": 50.0} and s["fraud_false_positives"] == {"n": 1, "of": 2, "pct": 50.0}
assert s["accuracy"]["n"] == 2 and s["code_decided_accuracy"]["pct"] == 100.0 and s["p95_seconds_with_model"] == 2.0
print("gate tests passed")
