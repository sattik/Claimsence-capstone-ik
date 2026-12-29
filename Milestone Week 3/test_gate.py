"""Run: python3 test_gate.py   (the CI gate rule, no model)"""
from evalspec import gate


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
print("gate tests passed")
