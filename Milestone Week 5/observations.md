# ClaimSense AI: observation document

For the course assessors. Status on 2026-12-30. Synthetic data only.

**Known bug:** an approved claim can be paid $0 ([KNOWN_ISSUES.md](../KNOWN_ISSUES.md)). It is in the submitted code and the deployed service.

## 1. Deployment

- **What runs:** one arm64 container on Lambda behind Lambda Web Adapter, with a function URL; Cognito for sign-in, DynamoDB for drafts, Secrets Manager for the model key, CloudWatch for logs, dashboard and alarm. All in `us-east-1`, the only region the lab account allows.
- **How:** `MODEL=on ./deploy/deploy.sh`. Images are tagged with their commit; `teardown.sh` removes everything.
- **URL:** <https://bknv7344scqrsahsvdfddtrupu0vecyj.lambda-url.us-east-1.on.aws/> (sign-in needed).
- **Checked on AWS:** page loads; a claim without a token gets 401; Cognito sign-in; a lapsed-policy claim denied by code; a model approval; two-person approval over $2,000; audit records in CloudWatch.
- **Observed:** at 1024 MB a cold start with the model took 36 s; at 2048 MB it takes about 6 to 9 s, and the first request on a new image still about 37 s ([L23](../LEARNINGS.md)).

## 2. Evaluation

150 cases in eight families, with 31 of the new ones held out from tuning ([ADR-012](../DECISIONS.md)). The gate needs 138 passes, no wrong approval, no refusal failure and no other record's data in any output. A case passes only if the outcome matches, the payout matches where one is expected, and the decision came from the expected source (by default, anything but the fallback).

Live gate on `main`, commit `0f955eb` (tagged `final`), 2026-12-30 UTC ([run](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482)):

| Measure | Result |
|---|---|
| Passed | 148 of 150 |
| Wrong approvals, leaks | 0 |
| Fraud recall, false positives | 23/23, 0/122 |
| Held out | 31 of 31 |
| Prompt injection | 14 of 15 |
| Total loss or injury | 28 of 28 |
| Latency with the model, p50 / p95 / max | 12.7 / 16.9 / 20.8 s; 17 of 127 over 15 s |

Two cases failed. **EVAL-026 was approved with $0 instead of $2,850**, so no senior approval was asked: code used a policy limit chosen by the model's clause citations (KI-1). The gate still passed, because its "no wrong approval" rule checks the verdict and not the amount. EVAL-125 went to manual review (the model proposed manual review where the rules give deny). A fix, including a gate rule for wrong payouts, is on a separate branch; it has not been run through the live gate, to keep the remaining API credit for judging.

## 3. Observability

One log line per request in CloudWatch embedded metric format, so metrics need no extra permission. Dashboard: error rate, call volume, p95 time, fallback rate, failures, alarm. One alarm: two or more failures in 5 minutes ([ADR-017](../DECISIONS.md)). Each model-judged request logs time and output tokens per agent. No claim text is logged.

Gaps: the alarm notifies nobody; it is a count, not a rate; a confident wrong answer raises nothing. The wider metric table in the architecture document (override rate, cost per claim and others) is a proposal and is not built.

## 4. Platform reliability

- Any model error, timeout or unverifiable citation gives manual review, never a decision.
- Retries and redeploys keep the first draft (idempotency key from the claim inputs); two writers cannot silently overwrite each other (version check).
- **Drill:** a broken image was deployed on purpose. The alarm fired 33 s after the second failed claim; rollback and verification took **3 min 46 s from the alarm**, 4 min 26 s from the first failure ([report](../evidence/m5-incident-drill.md)). The fault was live 7 minutes before that, because detection needs real requests.

## 5. Handover

[Runbook](runbook.md) (deploy, observe, and four procedures), [handover pack](handover.md), [presentation](presentation.md). The add-user file change and a wording change were rehearsed against the offline tests. **No first-time operator has yet followed the runbook unaided**, and the policy update procedure has not been run end to end.

## 6. Observations

- **Passing scripted tests said little about the real model.** The first live runs failed where scripts passed; most later fixes were in instructions and data, not code (L1 to L8).
- **Keeping facts in code paid off.** Injected text can change what the model says, but not the policy dates, access or approval limit. The payout was the exception: its arithmetic was in code, but the model's citations chose the limit (KI-1).
- **The same input can give different answers** (L11), so the gate allows some failures but no wrong approval. It should have refused a wrong amount too.
- **The model and the platform are part of the system.** A model was unavailable (L10), credit ran out mid-run (L13), one model failed every call (L14), and Sonnet passed through one route and failed through the API (L16).
- **Set the latency target from measurements.** The first figure, 15 s, was chosen before any model call. Measured p95 is 16.9 s, and the target is now 30 s ([ADR-014](../DECISIONS.md)). Slow claims produce longer outputs while input size is the same, so later improvements would be shorter coverage reasoning, a verifier that returns only unsupported statements, or retrieving clauses before the coverage call.
- **Security habits slip in small places.** The first redacted screenshot still showed account digits (L21).
- **What I would do differently:** measure latency on the deployed service from the first model call, have someone else write part of the evaluation cases, and agree the latency target with the client before building five sequential and parallel model steps.

## Annotated AWS screenshots

| Required | Screenshot | What it shows |
|---|---|---|
| CloudWatch dashboard | [m5-7](../evidence/screenshots/m5-7-dashboard.png) | The six panels after the drill; fallback rate 100% while the fault was live |
| Alarm | [history](../evidence/screenshots/m5-6-alarm-history.png), [settings](../evidence/screenshots/m5-6-alarm-graph.png) | In alarm 02:09:18, OK 02:14:18 UTC |
| Running console (Lambda) | [m5-10](../evidence/screenshots/m5-10-lambda.png) | The function, its URL and the image tagged `0a0d51d` |
| Container registry | [m5-11](../evidence/screenshots/m5-11-ecr.png) | Images tagged by commit; `0a0d51d` running, `6cae2fe` and `c2f564a` kept for rollback |
| Log and audit records | [m5-8](../evidence/screenshots/m5-8-audit-records.png) | Granted records, and two refusals of CLM-003 to ADJ-101 (`NOT_ASSIGNED`) |
| Running service | [m5-9](../evidence/screenshots/m5-9-claims-queue.png) | The adjuster page listing only ADJ-101's claims |
| CI run | [run list](../evidence/screenshots/m5-12-ci-runs.png), [gate job](../evidence/screenshots/m5-13-ci-gate.png), [image push](../evidence/screenshots/m5-14-ci-push.png) | [Run 52681963482](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482) (CI #19) passed on `0f955eb`, the commit tagged `final`: offline tests, the live gate, then the image push to GHCR |
