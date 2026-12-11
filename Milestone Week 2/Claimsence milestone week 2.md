The statement of work is in [SoW.pdf](SoW.pdf).


Pricing Model & Risk Register


1. Pricing Model & Underlying Assumptions

Engagement Fee Structure: Fixed-Fee Milestone Delivery ($45,000) + Pass-Through AWS & LLM Consumption.

Component	Cost / Rate	Basis & Assumptions
FDE Engineering Delivery (5 Weeks)
	$45,000 flat	1 Senior FDE × 200 hours ($225/hr blended), split across Discovery/Design ($15k) and Build/Handover ($30k).
OpenAI API Inference (Dev + CI + Eval)
		~$450 / month	Five agents, about 18,500 input and 2,300 output tokens per claim, across 50 CI runs a month of 150 cases (7,500 evaluations) at about $0.06 each.
AWS Hosting & Observability
	~$140 / month	ECS Fargate (2 vCPU, 4GB RAM), ECR container registry, S3 synthetic corpus bucket, and CloudWatch custom metrics/alarms.

Model usage per claim (estimate, to be measured in Week 3):

Agent	Input tokens	Output tokens
Coverage (including search)	5,000	500
Fraud	3,500	500
Injury and damage	3,000	300
Drafting	3,000	700
Verifier	4,000	300
Total	18,500	2,300

Price assumed: $2 input and $10 output per 1M tokens (mid-tier model; third-party price list, December 2026, to be confirmed on OpenAI's pricing page). Production usage at this rate is about $60 per 1,000 claims.

Key Assumptions:
• Client provides timely feedback on weekly milestone artifacts within 2 business days.
• Synthetic policy corpus remains under 500 clauses (fitting cleanly in lightweight vector/hybrid search without dedicated cluster overhead).
• Production traffic scaling beyond 10,000 claims/month will be priced separately post-handover.

2. Risk Register (5 Anticipated Failure Modes)


ID	Risk Description	Likelihood	Impact	Mitigation Strategy
R-01
	Prompt Injection in Claim Documents: Malicious text inside a repair estimate or FNOL overrides model instructions to force an APPROVE verdict on a lapsed policy.	High	Critical	Enforce policy status, dates, and payout math in deterministic Python outside the LLM; treat document text strictly as untrusted XML-delimited data; test via Week 5 adversarial evals.
R-02
	Citation Hallucination: Coverage agent cites non-existent policy clause IDs or misattributes exclusions.	Medium	High	Validate every returned clause_id in Python against the exact set of IDs retrieved by the RAG tool; fail the response if an unretrieved ID is cited.
R-03
	Cross-Record Leakage / Broken Access Control: An unauthorized adjuster queries a restricted claim or prompts the agent to summarize another claim ID.	Medium	Critical	Enforce JWT + claim-assignment RBAC in FastAPI middleware before any database read or agent call; scope retrieval queries strictly to the single requested claim_id.
R-04
	Duplicate Write Side-Effects on Retry: Network timeouts cause the co-pilot to write duplicate draft decisions to the Claims Management System.	Medium	Medium	Require a deterministic idempotency_key (SHA-256 of the claim, policy and document inputs; no commit SHA or model output) on all CMS write requests, so retries and redeploys are ignored as duplicates.
R-05
	Model/Prompt Regression Degrading Accuracy or Latency: A prompt edit drops fraud recall or pushes p95 latency past 15s.	Medium	High	Block container image pushes in CI if evaluation metrics drop below thresholds; configure CloudWatch p95/error alarms with a documented rollback runbook (verified in Week 5 drill).


