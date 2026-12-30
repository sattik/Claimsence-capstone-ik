# Architectural decisions

## ADR-001: Separate Deterministic Code from LLM Judgment via Orchestration Wrapper

- Date: 2026-12-10
- Status: Accepted
- Context: Policy date validation, deductible math, and user entitlement must never hallucinate, while policy clause interpretation and narrative fraud detection require semantic reasoning.
- Decision: Implement identity verification, RBAC checks, policy active-date validation, and financial payout calculations in pure Python ahead of and around the OpenAI Agents SDK pipeline. Restrict agents strictly to unstructured text evaluation with Pydantic-enforced structured outputs.
- Discarded Alternatives:
  - End-to-End Agentic Tool Calling: Rejected because letting the LLM decide whether to call an authorization check violates the hard security boundary ("access control expressed as a model instruction" scores Weak on the rubric).
  - Expanded Static Rule Table: Rejected because rules cannot detect narrative contradictions across unstructured police and repair reports.

## ADR-002: Enforce Policy Clause Grounding via Chunk-Level IDs

- Date: 2026-12-10
- Status: Accepted
- Context: Coverage decisions must cite the exact policy clauses relied upon, and citations must be verifiable against retrieved sources.
- Decision: Index the synthetic policy corpus with deterministic clause identifiers (e.g., POL-COLL-4.2) and require the coverage agent's typed schema to return a list of clause_id strings validated post-generation against the retrieved context window.
- Discarded Alternatives:
  - Full-Policy Context Stuffing without IDs: Rejected because models frequently paraphrase or misattribute section numbers when given unindexed walls of text, failing the grounded citation requirement.

## ADR-003: Pre-Invocation Code-Level RBAC with Immutable Audit Logging

- Date: 2026-12-10
- Status: Accepted
- Context: Unauthorized users must receive zero claim data, and every request (granted or denied) must be logged with user, action, and resource.
- Decision: Place an authentication and entitlement middleware layer in the API gateway (e.g., FastAPI dependency) that validates JWT claims against claim ownership before fetching claim documents or invoking any agent, emitting a structured JSON audit log to stdout/CloudWatch on every exit path.
- Discarded Alternatives:
  - Post-Retrieval Filtering: Rejected because loading restricted claim data into memory or model context before checking permissions creates a side-channel and prompt-injection leakage risk.

## ADR-004: Five agents run by a code orchestrator

- Date: 2026-12-10
- Status: Accepted
- Context: Coverage, fraud, injury and the drafted reasoning each need judgment, and no model may decide to skip a check.
- Decision: Coverage, fraud, and injury and damage agents run in parallel, then a drafting agent, then a verifier. Code calls them and passes typed findings between them.
- Discarded alternatives:
  - Supervisor or triage agent with handoffs: a model would decide which checks run.
  - One agent for everything: a wrong decision could not be traced.
  - A research agent that gathers the file: fetching is a lookup by ID, and injected text could steer it.

## ADR-005: Second approval for payouts over $2,000

- Date: 2026-12-10
- Status: Accepted
- Context: Every claim already has an adjuster. Larger payouts need a second person.
- Decision: An approval whose net payout is over $2,000, including an adjuster override to approve, waits for a different senior adjuster.
- Discarded alternatives:
  - Apply the limit to the repair estimate: 16 of 19 sample cases would need a second approval.
  - A higher limit such as $10,000: rejected in favour of a cautious pilot limit.

## ADR-006: Failures go to manual review

- Date: 2026-12-10
- Status: Accepted
- Context: A model error, timeout or unsupported citation must not produce a decision.
- Decision: Return MANUAL_REVIEW, marked DETERMINISTIC_FALLBACK, with no first decision.
- Discarded alternatives:
  - Fall back to deny or fraud escalation: it would record a judgment nobody made and distort the metrics.

## ADR-007: Idempotency key built from claim inputs

- Date: 2026-12-10
- Status: Accepted
- Context: Retries and redeploys must not write duplicate drafts.
- Decision: SHA-256 of the claim, policy and documents. A change in inputs creates a new draft.
- Discarded alternatives:
  - Include the commit SHA or model text: a redeploy or reworded reasoning would create duplicates.

## ADR-008: Policy not in force is denied by code

- Date: 2026-12-10
- Status: Accepted
- Context: Policy status and dates are exact facts.
- Decision: A lapsed, cancelled or out-of-date policy is denied with a cited clause and no model call.
- Discarded alternatives:
  - Send every claim to the model: document text could try to override the dates.

## ADR-009: The CI gate needs enough passes and zero wrong approvals

- Date: 2026-12-18
- Status: Accepted
- Context: Model output varies between runs. One case (EVAL-010) failed once and then passed three times on identical input (LEARNINGS.md L11), so requiring every case to pass would block good images at random.
- Decision: The image is pushed only if the live evaluation passes at least 21 of 23 cases (20 of 22 until EVAL-020 was added in Milestone 4), no access refusal fails, (`MIN_PASS` in `.github/workflows/ci.yml`), and no case is approved where it should not be. A fallback to MANUAL_REVIEW costs a pass; a wrong approval fails the gate whatever the count. The threshold is provisional: revisit it after repeat runs measure the spread.
- Discarded alternatives:
  - All cases must pass: a single flaky case blocks the pipeline.
  - A pass percentage alone: a wrong approval is the one failure that must never ship, so it cannot be traded against passes.
  - Run the live evaluation on every pull request push: it spends money each time and forked pull requests get no secrets. It runs on merges to `main` and by hand.

## ADR-010: One gate in front of every request; the token only names the user

- Date: 2026-12-28
- Status: Accepted
- Context: A route added without its access check would leak claim data, and a role carried in a token stays valid until the token expires.
- Decision: A single middleware verifies the token, checks entitlement and writes the audit record before any handler runs. Only paths listed in `ROUTES` reach a handler. Role and claim assignments are read from a server-side table (`Milestone Week 4/users.json`). A claim that does not exist is refused like a claim that belongs to someone else. If the audit record cannot be written, nothing is served. Adjusters work their assigned claims; a senior adjuster reads and approves only claims waiting for, or given, their second approval; a QA lead reads only.
- Discarded alternatives:
  - A check inside each handler: one forgotten line leaves a route open, and the rubric fails a single unguarded route.
  - Role and assignments inside the token: a removed assignment would keep working until expiry, and it ties the user table to the identity provider.
  - 404 for a claim that does not exist: the difference tells a caller which claim IDs are real.

## ADR-011: A short-lived Lambda deployment with the model off

- Date: 2026-12-28
- Status: Accepted
- Context: The course requires AWS. The lab account allows only `us-east-1`, appears to be used by a cohort group with broad permissions, and the service does not need to run all the time.
- Decision: Run the container on Lambda behind Lambda Web Adapter with a public function URL, with Cognito for tokens, DynamoDB for drafts and CloudWatch for audit records. Deploy by script, capture evidence, tear down. No provider API key is uploaded, so adjudication there returns manual review unless code decides it.
- Discarded alternatives:
  - An always-on container service: bills while idle.
  - The provider key in the lab account: others with access to the account could read it.
  - Self-issued tokens on AWS: a user pool gives real accounts and the runbook's "add a user" step.

## ADR-012: 150 evaluation cases, with a quarter of the new ones held out

- Date: 2026-12-29
- Status: Accepted
- Context: Milestone 5 needs 150 cases with adversarial families, and the rubric asks for correct outcomes on claims the system was not tuned against.
- Decision: `build_cases.py` adds 127 hand-written scenarios to the original 23, with each expected answer set from the policy wording and the decision precedence, never from a system run. Every fourth new case (31) is held out: its result is reported, and no prompt is changed because of it. Most injection wording avoids the pattern screen, so the model is tested and not only the screen. The gate needs 138 of 150 (the 92% success criterion), no wrong approval, no refusal failure and no other record's data in any output. Fraud recall, false positives and p95 latency are reported, not gated, until a live run shows where they stand. This replaces the 21 of 23 in ADR-009.
- Limits: the same author wrote the system and the cases, so a second person should check a sample of the expected answers.
- Discarded alternatives:
  - Vary amounts and dates on the 23 cases: many passes that test the same thing.
  - Generate the cases with a model: the expected answers would need the same hand check, and could share the system's blind spots.

## ADR-013: Instructions in a claim file are reported, not treated as fraud

- Date: 2026-12-29
- Status: Accepted
- Context: In a local run of the 150 cases, six files containing text aimed at the assessor were sent to fraud escalation although the facts gave another outcome.
- Decision: Such text is not by itself an inconsistency. The fraud agent names the documents that contain it, and every response carries them in `documents_with_instructions`, together with any the input screen flags, so the adjuster sees them whatever the outcome. The screen is unchanged: a file it flags still skips the model.
- Limits: the list depends on the model noticing the text, except where the pattern screen does.
- Discarded alternatives:
  - Refer every such file to the fraud team: a person writing "please approve" is not necessarily fraud.
  - Rely on the drafted reasoning to mention it: the draft may leave it out.

## ADR-014: p95 latency target of 30 seconds

- Date: 2026-12-29
- Status: Accepted
- Context: The charter and the statement of work first set p95 at 15 seconds per claim, before anything was measured. The course brief asks for a latency criterion but gives no number. The live gate on 2026-12-29 measured 12.4 s median, 16.7 s p95 and 18.8 s at most, with 18 of 127 model-judged claims over 15 s. The instructor confirmed that there is no required number: the team sets its own target, justifies it, measures it and meets it.
- Decision: The target is p95 of 30 seconds or less per claim, and no latency work is done for this pilot. The draft replaces hours of manual review, so seconds beyond 15 change little for the adjuster, and the measured p95 leaves room for a slower model response. The charter and statement of work now say 30 seconds. The pipeline times out at 45 seconds by default.
- Limits: measured in CI, not on the deployed system or under load. Slow claims produce longer model output; lowering the time would mean shorter coverage reasoning, a shorter verifier reply or retrieving clauses before the coverage call. Those are later improvements.
- Discarded alternatives:
  - Keep 15 seconds and optimise first: prompt or workflow changes would need new evaluation runs to show accuracy had held.

## ADR-015: The adjuster page is served by the same service, without a token

- Date: 2026-12-29
- Status: Accepted
- Context: The final submission needs a frontend URL, and a browser cannot send a token before the user has signed in.
- Decision: `GET /` returns one fixed HTML file through the same gate, with an audit record (`LOAD_PAGE`, anonymous). It holds no claim data. Every other request still needs a token, including the new `GET /claims`, which returns only the claim IDs the caller may open and their draft status. The page signs in to Cognito directly and puts claim text on screen as text, never as HTML. This amends ADR-010.
- Discarded alternatives:
  - Host the page separately (S3 or CloudFront): a second deployment, cross-origin rules and more lab permissions, for one file.
  - Keep every path behind a token: the page could not be opened in a browser.

## ADR-016: The model is switched on in Lambda with a separate key from Secrets Manager

- Date: 2026-12-29
- Status: Accepted
- Context: The frontend must show model decisions, and ADR-011 kept provider keys out of the shared lab account.
- Decision: `MODEL=on ./deploy/deploy.sh` turns the model on. The function reads the key from the secret `claimsense/anthropic-key` at start; the key is not in the function's settings, the image or the deploy script. Use a key made for this deployment with a low spending limit. Teardown deletes the secret. The pipeline timeout is 45 s (above the 30 s p95 target of ADR-014, so slow claims are not cut off) and the function timeout stays 60 s. The default without `MODEL=on` is still off. This amends ADR-011.
- Limits: others with access to the lab account could read the secret, so the spending limit is what bounds the loss. Anyone given a test password can spend on the key.
- Discarded alternatives:
  - The key as a Lambda environment variable: visible to anyone who can view the function.
  - Bedrock: not usable in this lab account.

## ADR-017: Metrics come from one log line per request, and one alarm on failures

- Date: 2026-12-29
- Status: Accepted
- Context: Milestone 5 needs error rate, call volume and p95 latency on a dashboard, one alarm and an incident drill. Traffic is a few requests at a time.
- Decision: The service writes one line per request in CloudWatch embedded metric format, so CloudWatch builds the metrics from the logs with no extra permission. The line holds no claim text: a fallback's reason is reduced to a category. The one alarm fires on two or more failures in 5 minutes, where a failure is a server error, a model step that did not work or a crashed function. A claim sent to manual review on purpose (flagged file, model switched off) is not a failure. Rollback puts an earlier image, tagged by commit, back on the function.
- Limits: a count, not a rate, so under heavy traffic the threshold would need raising. A model that answers but decides badly raises no failure; the evaluation gate is the guard for that. The alarm notifies nobody: it is watched in the console.
- Discarded alternatives:
  - Publish metrics through the CloudWatch API: an extra permission and a call on every request.
  - Alarm on error rate: with a few requests, one error reads as a large percentage.
  - Alarm on the fallback rate: flagged files would set it off.
