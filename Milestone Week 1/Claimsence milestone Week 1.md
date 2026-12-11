Engagement Charter: ClaimSense AI Co-Pilot


1. Executive Summary & Core Bottleneck

Client: [Motor Insurer Name]
Engagement Duration: 5 Weeks (Discovery to Handover)
Primary Bottleneck: Adjusters currently spend hours manually cross-referencing three disconnected systems to reconcile policy wording against multi-document claim narratives. This manual context-switching and unrecorded decision rationale—rather than simple rule lookups—governs adjuster throughput and causes high variance in first-pass adjudication.

2. System Integration Points

The co-pilot interfaces with three core client systems via a participant-owned authenticated gateway:
1. Claims Management System (CMS): Reads claim intake metadata, loss dates, and claimant details; writes proposed first-pass decisions and audit statuses (idempotently).
2. Policy Administration System (PAS): Reads active policy status, coverage limits, deductibles, and effective dates to verify deterministic eligibility.
3. Document Store (DMS): Retrieves unstructured claim artifacts (FNOL reports, police reports, repair estimates, medical summaries) and policy wording clauses.

3. Scope & Fixed Constraints

• In Scope: Automated first-pass decisioning across four outcomes (Approve, Deny, Escalate for Fraud/SIU, Escalate for Total Loss/Injury), evidence-cited reasoning, and strict RBAC enforcement.
• Out of Scope: Autonomous final claim payouts (a licensed adjuster confirms every outcome) and ingestion of live PII/production data.
• Non-Negotiable Guardrails:
	1. Deterministic Code: Identity, authorization, policy date checks, and financial math run strictly in Python code.
	2. Cited Model Judgment: LLMs evaluate narrative consistency and policy clause applicability, citing exact source IDs.
	3. Synthetic Data Only: Zero production or PII data enters any environment.

Stakeholder Map, RACI & Success Criteria


1. Stakeholder Map & RACI Matrix

• R = Responsible | A = Accountable | C = Consulted | I = Informed

Deliverable / Gate	Forward Deployed Engineer (You)	Head of Claims Operations (Approver)	Senior Claims QA Lead (Reviewer)	Licensed Claims Adjuster (Daily User)	CISO / InfoSec Lead (Rollout Blocker)	Senior Claims Adjuster (Second Approver)
Engagement Charter & Scope
	R	A	C	C	I	I
Trust Boundary & RBAC Rules
	R	I	I	I	A (Can Block)	I
Evaluation Suite & Quality Gate
	R	I	A (Reviewer)	C	I	I
Daily First-Pass Adjudication
	I	I	C	R / A (Daily User)	I	C
Production Go-Live Sign-Off
	R	A (Approver)	C	I	C (Can Block)	C
Second Approval of Payouts over $2,000
	I	I	I	R	I	A / R

• Approver: Head of Claims Operations (signs off on SoW, pricing, and final handover).
• Reviewer of Co-Pilot Output: Senior Claims QA Lead (audits reasoning citations and evaluation accuracy).
• Daily User: Licensed Claims Adjuster (reviews co-pilot draft decisions and confirms final outcomes).
• Second Approver: Senior Claims Adjuster (approves any payout over $2,000; added 2026-12-10).
• Who Can Block Rollout: CISO / InfoSec Lead (blocks deployment if RBAC, audit logging, or synthetic-data boundaries fail).

2. Quantified Success Criteria

(Defined to objectively settle post-engagement acceptance)
1. Decision Accuracy: ≥ 92% agreement with Senior QA ground-truth verdicts across the 150-case evaluation suite, with 100% accuracy on deterministic policy/math checks and 0% cross-record leakage on adversarial tests.
2. Pipeline Latency: p95 end-to-end latency ≤ 15 seconds per claim (reducing first-pass review from hours to minutes).
3. Adjuster Confirmation Rate: ≥ 85% of co-pilot first-pass recommendations confirmed by licensed adjusters without requiring structural rework of the cited reasoning.
4. Fraud Routing Accuracy: ≥ 90% recall (sensitivity) on true fraud/inconsistency test cases while keeping false-positive SIU escalations ≤ 15%.


The architectural decisions log is in [DECISIONS.md](../DECISIONS.md).
