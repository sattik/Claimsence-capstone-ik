# ClaimSense AI: handover pack

For the client: Head of Claims Operations, Senior Claims QA Lead, CISO / InfoSec, and whoever will run the service. Status on 2026-12-30. All data is synthetic.

**Known bug:** an approved claim can be paid $0 instead of the amount owed, which also skips the senior approval. It is in the delivered code and the deployed service. Check the amount on every approval. See [KNOWN_ISSUES.md](../KNOWN_ISSUES.md).

## What you are receiving

A claims co-pilot that drafts a first decision (approve, deny, refer for fraud, or refer for total loss or injury) with the clauses and documents it relied on. A licensed adjuster confirms every outcome. Approvals paying over $2,000 need a second, senior adjuster. It is a **pilot on simulated systems**, not a production system.

## The pack

| Artefact | Where |
|---|---|
| Engagement charter, stakeholder map, RACI, success criteria | [Milestone Week 1](../Milestone%20Week%201/Claimsence%20milestone%20week%201.md) |
| Statement of work | [SoW.pdf](../Milestone%20Week%202/SoW.pdf) |
| Pricing and risk register | [Week 2 document](../Milestone%20Week%202/Claimsence%20milestone%20week%202.md) |
| Architecture, as designed | [architecture.md](../Milestone%20Week%202/architecture.md) |
| Architecture, as built | [architecture-as-built.md](architecture-as-built.md) |
| Decisions and their reasons | [DECISIONS.md](../DECISIONS.md) |
| Known issues | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) |
| Failures met and how they were fixed | [LEARNINGS.md](../LEARNINGS.md) |
| Code: contracts, grounding, pipeline, access | [Week 2](../Milestone%20Week%202/), [Week 3](../Milestone%20Week%203/), [Week 4](../Milestone%20Week%204/) |
| 150 evaluation cases | [cases_v2.json](../Milestone%20Week%202/cases_v2.json) |
| Deployment scripts | [deploy](../deploy/) |
| CI and the evaluation gate | [ci.yml](../.github/workflows/ci.yml) |
| Incident drill report | [m5-incident-drill.md](../evidence/m5-incident-drill.md) |
| Evidence and screenshots | [evidence](../evidence/) |
| Operator runbook | [runbook.md](runbook.md) |
| Observation document | [observations.md](observations.md) |
| Presentation and demonstration script | [presentation.md](presentation.md) |

## Acceptance criteria, as measured

| Criterion (statement of work) | Threshold | Result | Status |
|---|---|---|---|
| Decision accuracy | ≥ 92% | 148 of 150 (98.7%) | Met, with the limit below |
| Deterministic checks (date, payout) | 100% | One wrong payout on the final run: EVAL-026 approved with $0 instead of $2,850 ([run](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482)) | **Not met** (KI-1) |
| Fraud routing: recall, false positives | ≥ 90%, ≤ 15% | 23 of 23; 0 of 122 | Met |
| Entitlement refusal and leakage | 100%, 0 leaks | All refusal and leakage cases passed | Met |
| Senior approval over $2,000 | 100% | Enforced in code on the calculated amount; EVAL-026 was calculated as $0, so none was asked | **Not met** for that case (KI-1) |
| Attribution | 100% | Every response states `decided_by` | Met |
| Latency p95 per claim | ≤ 30 s on the deployed system | 16.9 s in CI; not yet measured across the suite on the deployed system | Met in CI |
| Adjuster confirmation rate | ≥ 85% of at least 30 claims | No adjuster has reviewed drafts | **Not measured** |
| Operability by a first-time operator | All 4 procedures, unaided | Runbook written; no unaided walkthrough yet | **Not yet shown** |
| Reproducible evidence on the final commit | Passes gate | Gate passed on `0f955eb`, tagged `final`: 148 of 150 ([run](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482)). Its rules did not check payout amounts | Met, with KI-1 |

**The limit on accuracy:** the same author wrote the system and the test cases. A Senior Claims QA Lead should check a sample of the expected answers before relying on the figure.

## Differences from the statement of work

These need your agreement, through change control, before sign-off.

| Statement of work says | What was built |
|---|---|
| Models from the OpenAI API | Claude Sonnet 5.6 from the Anthropic API, run through the OpenAI Agents SDK. The data annex and subprocessor list must name Anthropic, and its retention terms must be checked |
| Audit and operational logs kept 90 days | 30 days |
| Simulated client systems on AWS | Records are loaded from the evaluation cases inside the container; only drafts are in DynamoDB |
| Pricing assumes ECS Fargate and S3 | Lambda, DynamoDB, Cognito, CloudWatch. The $140 monthly hosting estimate has not been recalculated |

## Open risks and limits

| Item | Effect | Suggested action |
|---|---|---|
| An approval can pay $0 (KI-1) | A claimant is underpaid and the senior approval is skipped | Check every approved amount; merge and deploy the fix in the next version |
| The alarm notifies nobody | A failure is seen only if someone looks | Add email or chat notification before real use |
| No unaided operator walkthrough | Gaps in the runbook may remain | Have a person who did not build it run all four procedures |
| The adjuster page loads without a token | It holds no claim data; every data request is checked | CISO to accept ([ADR-015](../DECISIONS.md)) |
| Users and policy wording are inside the image | Every change is a deployment, and a rollback reverts them | Move both to a managed store |
| The injection screen is a pattern match | Some wording will pass it | Keep access, dates, money and approvals in code, as now |
| A model that answers but decides badly raises no alarm | Quality drift is not seen in operation | Track adjuster overrides; rerun the gate on every change |
| The verdict form stores no reason | Overrides cannot be analysed | Add a reason field |
| Audit records are CloudWatch log lines | Someone with account rights can delete them | Export to write-once storage for real use |
| Synthetic data only | Nothing here approves real claims data | A separate controls review and change order |

## Cost

Delivery fee: $45,000 fixed, paid 30% at M2, 40% at M3, 30% at M5. Model use: about 4 to 5 US cents per claim that reaches the model; a full 150-case evaluation about $6. Claims decided by code cost nothing in model use.

## Ownership and exit

On final payment the client owns the code, agent definitions, prompts, schemas, policy clause index, evaluation sets, infrastructure definitions and runbook (statement of work, section 7). Within ten business days of the end, the vendor deletes the engagement data it controls, revokes access and confirms in writing (section 12). `./deploy/teardown.sh` removes the AWS resources. The model key and the CI secret `ANTHROPIC_API_KEY` must be revoked separately.

## Handover checklist

- [ ] Client has repository access
- [ ] Operator has an AWS profile and has run the four runbook procedures unaided
- [ ] Client's own model key is in Secrets Manager and in GitHub; the vendor's is revoked
- [ ] Test users removed or their passwords reset
- [ ] Differences from the statement of work agreed or listed as open
- [ ] QA Lead has sampled the evaluation answers
- [ ] Head of Claims Operations signs
