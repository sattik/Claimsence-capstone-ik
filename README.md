# ClaimSense AI capstone

A claims adjudication co-pilot for a motor insurer: it drafts a first decision with cited evidence, and a licensed adjuster confirms every outcome. Synthetic data only.

**Known bug:** an approved claim can be paid $0 instead of the amount owed. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

## Where things are

| Item | File |
|---|---|
| Progress | [TRACKER.md](TRACKER.md) |
| Architectural decisions | [DECISIONS.md](DECISIONS.md) |
| Failures, evidence and fixes | [LEARNINGS.md](LEARNINGS.md) |
| Milestone 1: charter, RACI, success criteria | [Milestone Week 1](Milestone%20Week%201/) |
| Statement of work | [SoW.pdf](Milestone%20Week%202/SoW.pdf) |
| Architecture, as designed | [architecture.md](Milestone%20Week%202/architecture.md) |
| Architecture, as built | [architecture-as-built.md](Milestone%20Week%205/architecture-as-built.md) |
| Pricing and risk register | [Week 2 document](Milestone%20Week%202/Claimsence%20milestone%20week%202.md) |
| Typed contracts | [contracts.py](Milestone%20Week%202/contracts.py) |
| Policy clause corpus | [policy_clauses.json](Milestone%20Week%202/policy_clauses.json) |
| Citation checks | [grounding.py](Milestone%20Week%202/grounding.py) |
| Pipeline, rules, guardrails, agents (Milestone 3) | [Milestone Week 3](Milestone%20Week%203/) |
| Access boundary and audit (Milestone 4) | [Milestone Week 4](Milestone%20Week%204/) |
| Operator runbook | [runbook.md](Milestone%20Week%205/runbook.md) |
| Handover pack | [handover.md](Milestone%20Week%205/handover.md) |
| Observation document | [observations.md](Milestone%20Week%205/observations.md) |
| Client presentation and demonstration script | [presentation.md](Milestone%20Week%205/presentation.md) |
| Recorded evidence | [evidence](evidence/) |
| Evaluation cases (current) | [cases_v2.json](Milestone%20Week%202/cases_v2.json), 150 cases built by [build_cases.py](Milestone%20Week%202/build_cases.py) |

## Check the contracts

Needs Python 3.12 or later.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
(cd "Milestone Week 2" && python3 test_contracts.py && python3 test_grounding.py)
(cd "Milestone Week 3" && python3 test_retrieval.py && python3 test_pipeline.py && python3 test_gate.py && python3 test_trace.py)
(cd "Milestone Week 4" && python3 test_access.py && python3 test_telemetry.py)
```

Live agents (needs an API key and network): copy `.env.example` to `.env` and add one provider key (`ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` or `GEMINI_API_KEY`), then `cd "Milestone Week 3" && python3 run_eval.py`.

## Evaluation

[cases_v2.json](Milestone%20Week%202/cases_v2.json) holds 150 cases: ordinary claims, fraud, prompt injection, cross-record leakage, forced auto-decision and entitlement refusal. To change a case, edit [build_cases.py](Milestone%20Week%202/build_cases.py) and run it.

The gate passes with at least 138 of 150, no wrong approval, no refusal failure and no other record's data in any output (ADR-012). `python3 run_eval.py --min-pass 138 --report report.json` also reports accuracy by family, fraud recall, false positives and p95 latency. It calls the model and costs money.

## Run the access boundary

Every request needs a signed token. Role and claim assignments are in [users.json](Milestone%20Week%204/users.json). Locally, from `Milestone Week 4`:

```bash
python3 make_token.py keys
CLAIMSENSE_JUDGE=off CLAIMSENSE_JWT_PUBLIC_KEY=local_public.pem uvicorn api:create_app --factory
curl -H "Authorization: Bearer $(python3 make_token.py token ADJ-101)" localhost:8000/claims/CLM-001   # in a second shell
```

`CLAIMSENSE_JUDGE=off` keeps the model out, so nothing is charged. Without it, and with a provider key set, `adjudicate` calls the model.

The adjuster page is at `http://localhost:8000/`. Locally it asks for a token from `make_token.py`; on AWS it asks for a user ID and password.

| Route | What it does |
|---|---|
| `GET /` | The adjuster page: no token, no claim data |
| `GET /claims` | The claim IDs you may open, with any draft status |
| `GET /claims/{id}` | Claim, policy, documents and the current draft |
| `POST /claims/{id}/adjudicate` | Run the pipeline and store a draft |
| `POST /claims/{id}/confirm` | The adjuster accepts or overrides |
| `POST /claims/{id}/senior-approval` | Second approval for a payout over $2,000 |

## Deploy to AWS

With an AWS CLI profile named `claimsense`, and Podman running:

```bash
./deploy/deploy.sh                                                              # model off, no API key needed
python3 deploy/set_password.py ADJ-101                                          # a password for the page, printed once
python3 deploy/two_user_test_aws.py --out evidence/m4-two-user-access-aws.md    # needs requirements.txt installed
./deploy/teardown.sh                                                            # removes everything, and the model key secret
```

`deploy.sh` prints the function URL; open it in a browser.

To switch the model on (ADR-016), first create the secret with a separate, low-limit Anthropic key. This keeps the key out of your shell history:

```bash
read -rs KEY && AWS_PROFILE=claimsense aws secretsmanager create-secret --region us-east-1 \
  --name claimsense/anthropic-key --secret-string file://<(printf %s "$KEY"); unset KEY
MODEL=on ./deploy/deploy.sh
```

With the model on, each new adjudication is charged to that key.

## Run in a container (Podman)

```bash
podman build -t claimsense:dev . && podman run --rm claimsense:dev          # offline tests
podman run --rm --env-file .env claimsense:dev python run_eval.py            # live evaluation (costs money)
```

With a compose provider installed (`brew install podman-compose`), `podman compose up` is the one-command start. It runs the offline tests, and `podman compose --profile eval up eval` runs the live evaluation.
