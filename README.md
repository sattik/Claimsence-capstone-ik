# ClaimSense AI capstone

A claims adjudication co-pilot for a motor insurer: it drafts a first decision with cited evidence, and a licensed adjuster confirms every outcome. Synthetic data only.

## Where things are

| Item | File |
|---|---|
| Progress | [TRACKER.md](TRACKER.md) |
| Architectural decisions | [DECISIONS.md](DECISIONS.md) |
| Failures, evidence and fixes | [LEARNINGS.md](LEARNINGS.md) |
| Milestone 1: charter, RACI, success criteria | [Milestone Week 1](Milestone%20Week%201/) |
| Statement of work | [SoW.pdf](Milestone%20Week%202/SoW.pdf) |
| Architecture | [architecture.md](Milestone%20Week%202/architecture.md) |
| Pricing and risk register | [Week 2 document](Milestone%20Week%202/Claimsence%20milestone%20week%202.md) |
| Typed contracts | [contracts.py](Milestone%20Week%202/contracts.py) |
| Policy clause corpus | [policy_clauses.json](Milestone%20Week%202/policy_clauses.json) |
| Citation checks | [grounding.py](Milestone%20Week%202/grounding.py) |
| Pipeline, rules, guardrails, agents (Milestone 3) | [Milestone Week 3](Milestone%20Week%203/) |
| Evaluation cases (current) | [cases_v1.json](Milestone%20Week%202/cases_v1.json) |

## Check the contracts

Needs Python 3.12 or later.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
(cd "Milestone Week 2" && python3 test_contracts.py && python3 test_grounding.py)
(cd "Milestone Week 3" && python3 test_retrieval.py && python3 test_pipeline.py)
```

Live agents (needs an API key and network): copy `.env.example` to `.env` and add one provider key (`ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` or `GEMINI_API_KEY`), then `cd "Milestone Week 3" && python3 run_eval.py`.

## Run in a container (Podman)

```bash
podman build -t claimsense:dev . && podman run --rm claimsense:dev          # offline tests
podman run --rm --env-file .env claimsense:dev python run_eval.py            # live evaluation (costs money)
```

With a compose provider installed (`brew install podman-compose`), `podman compose up` is the one-command start. It runs the offline tests, and `podman compose --profile eval up eval` runs the live evaluation.
