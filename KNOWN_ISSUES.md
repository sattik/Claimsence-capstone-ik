# Known issues

## KI-1. An approved claim can pay $0

**Status:** known bug in `final` (`0f955eb`) and in the deployed service. The fix is on the branch [`known-bug/zero-payout`](https://github.com/sattik/Claimsence-capstone-ik/tree/known-bug/zero-payout) and is planned for the next version. It is not merged or deployed, to keep the remaining API credit for judging.

### Problem statement
A valid collision claim can be approved with a payout of $0 instead of the amount owed. Because $0 is under the $2,000 limit, the senior approval that the real amount needs is not asked for.

Seen on EVAL-026 in [gate run 52681963482](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482): approved with $0, expected $2,850. The gate still passed (148 of 150), because its "no wrong approval" rule checked the verdict and not the amount.

### Root cause
`rules.py` used the comprehensive limit whenever the model's coverage step cited any comprehensive (`POL-COMP`) clause. In EVAL-026 it cited `POL-COLL-1.1` and `POL-COMP-1.2`. The policy has no comprehensive cover, so that limit is 0. A model citation was choosing a money value.

The model never calculates or supplies an amount. However, code used the model's clause citations to select the policy limit, so a model judgment could change the payout. That is a design defect against the constraint that monetary calculations are never delegated to a model.

Whether it happens depends on which clauses the model cites, so the same claim can pay correctly on one run and $0 on another.

### Proposed fix (implemented on [the fix branch](https://github.com/sattik/Claimsence-capstone-ik/tree/known-bug/zero-payout), not on `main`)
| Change | File |
|---|---|
| Take the limit from the covers the policy carries; with both, pay only if both give the same amount | `Milestone Week 3/rules.py` |
| Send the claim to manual review when the paying cover cannot be told | `Milestone Week 3/rules.py`, `pipeline.py` |
| Fail the gate on any approval with a wrong payout | `Milestone Week 3/evalspec.py`, `run_eval.py` |
| Tests for the failing citations and the new gate rule | `Milestone Week 3/test_pipeline.py`, `test_gate.py` |

### What has been checked on the fix branch
- Offline tests.
- All 150 cases through the local `claude -p` adapter, which is not the API path the gate uses: 149 passed, with no wrong payout, wrong approval or leak. EVAL-125 went to manual review.
- That run was made before the last change, the rule for policies with both covers. No case has both covers, and that rule is covered by unit tests only.
- **Not** run through the live gate, and **not** deployed.

### Still needed after this fix
Add a loss type to the claim record from the claims system, and let code map it to the limit. Until then, a claim on a policy with both covers goes to manual review whenever the two limits give different amounts.

### Until it is fixed
Check the payout amount on every approval. Treat a $0 approval as wrong and have a person decide the claim.
