# ClaimSense AI: progress tracker

Last updated: 2026-12-29

`[x]` done · `[ ]` not done (**partial** or **drafted** is noted on the line)

## Current status

| Section | Done | Total |
|---|---|---|
| Milestone 1: Discovery and scoping | 5 | 5 |
| Milestone 2: SoW, pricing, architecture | 6 | 7 |
| Submission 1: Checkpoint | 1 | 4 |
| Milestone 3: Production agents | 5 | 5 |
| Milestone 4: Integration and access control | 5 | 5 |
| Milestone 5: Evaluation and handover | 5 | 6 |
| Submission 2: Final | 0 | 6 |

**Next up:** give the presentation (M5.5), retake the console screenshots (S2.6), latency work, then the final gate run and the `final` tag. The AWS deployment is up with the model on; `./deploy/teardown.sh` removes it.

**Live gate:** ask before any run; pull requests that do not need it carry `[skip ci]` in the title.

**Model:** Claude Sonnet 5.6 through the Anthropic API (`ANTHROPIC_API_KEY` in `.env` and in GitHub secrets; PR #9). CI gate on `main` 2026-12-29 (commit 281b794, [run](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52639528090)): 148/150, no wrong approval or access leak, image pushed to GHCR. A full run of 150 cases costs about $6, and every push to `main` runs one. Put `[skip ci]` in the pull request title for docs-only changes.

**Open:** latency against the 15 s target (L2; p95 16.7 s with the model in the 2026-12-29 gate); AWS setup (M2.7) is deferred.

## Milestone 1: Discovery and scoping (Week 1)

- [x] M1.1 Engagement charter (1–2 pages): three client systems and integration points
- [x] M1.2 Stakeholder map and RACI
- [x] M1.3 Four quantified success criteria
- [x] M1.4 `DECISIONS.md` with at least three dated decisions (`DECISIONS.md`)
- [x] M1.5 20 evaluation cases across all four outcomes, including adversarial

## Milestone 2: SoW, pricing and architecture (Week 2)

- [x] M2.1 Statement of work, two pages (`SoW.pdf`; vendor and client names still to fill in)
- [x] M2.2 Architecture diagram: every data flow labelled, code vs model boundary marked
- [x] M2.3 Pricing model with assumptions
- [x] M2.4 Risk register: five risks with likelihood, impact, mitigation
- [x] M2.5 Typed input and output contracts for all three systems, with idempotency rules
- [x] M2.6 Synthetic data shapes for claims, policies, documents (`contracts.py` and 20 validating cases)
- [ ] M2.7 AWS account provisioned, resources evidenced (**deferred**; account exists)

## Fixes found in review

- [x] F1 Make all 20 cases validate against `contracts.py` (document `doc_type`, `claim_id`, `created_at`; optional `collision_limit`)
- [x] F2 Add request types for policy lookup, document retrieval and claim read
- [x] F3 Base the idempotency key on the claim and a hash of its inputs, not `commit_sha` or model text (also update risk R-04)
- [x] F4 Let the response show whether code or the model decided the outcome
- [x] F5 Reword the "Zero-data-retention API headers" claim in the SoW
- [ ] F6 Add more real fraud cases (only 016 and 017 today)
- [x] F7 Split `DECISIONS.md` into its own file

## Submission 1: Checkpoint (due before the Week 3 session)

- [x] S1.1 Capstone repository URL: https://github.com/sattik/Claimsence-capstone-ik
- [ ] S1.2 Declaration of completed Milestone 1 and 2 deliverables
- [ ] S1.3 Screenshot of the running service or provisioned resources
- [ ] S1.4 Statement of outstanding blockers

## Milestone 3: Production agents (Week 3)

- [x] M3.1 Agents on the OpenAI Agents SDK with strict typed outputs (`agents_sdk.py`; five agents running Claude Sonnet 5.6 through LiteLLM)
- [x] M3.2 Container build; stack starts with a single command (`podman compose up` builds the image and runs the offline tests; verified 2026-12-18. The live evaluation is `podman compose --profile eval up eval`)
- [x] M3.3 Policy retrieval; coverage cites clause IDs actually retrieved (`retrieval.py`, `grounding.py`; invented citations fall back to MANUAL_REVIEW, see LEARNINGS.md L8)
- [x] M3.4 CI where a failing evaluation gate blocks the image push (`.github/workflows/ci.yml`; first run on `main` 2026-12-18: gate 20/22 passed, image pushed to `ghcr.io/sattik/claimsence-capstone-ik`. A missing secret failed the gate and skipped the push, as designed)
- [x] M3.5 All four outcomes correct; model verdicts distinguishable from fallback (live, Sonnet 5.5 via OpenRouter: 21/22, no wrong approvals in any run. Caveats: one run-to-run miss, LEARNINGS.md L11; latency 9 to 16 s against the 15 s target, L2)

## Milestone 4: Integration and access control (Week 4)

- [x] M4.1 Data access boundary deployed and callable (Lambda function URL in `us-east-1`, model off, ADR-011; `evidence/m4-aws-resources.md`)
- [x] M4.2 Authorisation on every route; no valid token, no access (one gate for every request, ADR-010; `test_access.py`)
- [x] M4.3 Access control in code, before any agent runs (a refused request reads no client system)
- [x] M4.4 Two-user access test recorded on the same claim (on AWS: `evidence/m4-two-user-access-aws.md`)
- [x] M4.5 Audit record for every call, granted or denied (user, action, resource; JSON on stdout, read back from CloudWatch)

## Milestone 5: Evaluation, observability and handover (Week 5)

- [x] M5.1 150 evaluation cases with adversarial families; gate passes with model required (ADR-012; live on `main` 2026-12-29, [run](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52639528090): 148/150; fraud recall 23/23 with 0 false positives of 122; prompt injection 14/15; total loss and injury 27/28; other families all passed; held out 30/31. Both misses went to manual review: EVAL-091, held out, clause POL-BI-7.1 not retrieved; EVAL-125, the case states no cause of loss)
- [x] M5.2 Dashboard (error rate, call volume, p95 latency) and one alarm (ADR-017; `deploy/monitoring.py`; created on AWS 2026-12-29 and the alarm seen to fire. Dashboard and alarm screenshots in `evidence/`)
- [x] M5.3 Incident drill and one-page report with time to recovery (`evidence/m5-incident-drill.md`: 3 min 46 s from alarm to verified recovery)
- [x] M5.4 Runbook: add user, roll back, escalate a claim manually, update policy corpus (`Milestone Week 5/runbook.md`; not yet followed by a first-time operator)
- [ ] M5.5 Client presentation with live demo (**drafted**: `Milestone Week 5/presentation.md`; not yet given)
- [x] M5.6 Handover pack (`Milestone Week 5/handover.md`)

## Submission 2: Final (due end of Week 5, graded out of 100)

- [ ] S2.1 Codebase at the `final` tag
- [ ] S2.2 Deployed frontend URL, up until grading ends
- [ ] S2.3 Observation document (**drafted**: `Milestone Week 5/observations.md`; update after the final gate run)
- [ ] S2.4 Demo recording, 10 minutes or less
- [ ] S2.5 CI run on the submitted commit
- [ ] S2.6 Annotated AWS screenshot set (**partial**: dashboard and alarm; audit records, frontend, Lambda console and registry taken; CI run on the submitted commit to take)
