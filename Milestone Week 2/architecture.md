# ClaimSense AI: architecture

**Blue** is deterministic Python. **Orange** is model judgment. The model never decides identity, access, dates or money, and never touches a client system.

## 1. Overview

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart TB
    A["1. ACCESS<br/>Verify token and entitlement"]
    X["Refused: 403, no claim data"]
    B["2. GATHER (code)<br/>Claim, policy and documents"]
    G1["INPUT GUARDRAILS<br/>Schema, size, injection screen"]
    C{"3. RULES (code)<br/>Policy in force on loss date?"}
    subgraph MAS["4. JUDGE: multi-agent system, run by a code orchestrator"]
        D1["4a. Coverage agent<br/>with policy search tool"]
        D2["4b. Fraud agent"]
        D3["4c. Injury and damage agent"]
        D4["4d. Drafting agent"]
        D5["4e. Verifier agent<br/>does the evidence support it?"]
    end
    G2["OUTPUT GUARDRAILS<br/>Schema, cited IDs, no other claim IDs"]
    M["MANUAL_REVIEW<br/>no first decision"]
    E["5. DECIDE (code)<br/>Precedence, payout, approval limit"]
    F["6. CONFIRM<br/>Adjuster accepts or overrides"]
    S{"Approval paying over $2,000?"}
    H["Senior adjuster<br/>second approval"]
    Z["Final outcome recorded"]

    A -->|"not entitled"| X
    A -->|"entitled"| B
    B -->|"records and documents"| G1
    G1 -->|"checked input"| C
    G1 -->|"blocked input"| M
    C -->|"no: deny by rule"| E
    C -->|"yes: facts and wording query"| D1
    C -->|"yes: facts and documents"| D2
    C -->|"yes: facts and documents"| D3
    D1 -->|"coverage finding"| D4
    D2 -->|"fraud finding"| D4
    D3 -->|"injury and damage finding"| D4
    D4 -->|"draft and citations"| D5
    D5 -->|"supported judgment"| G2
    D5 -->|"unsupported"| M
    G2 -->|"valid"| E
    G2 -->|"invalid, error or timeout"| M
    M -->|"adjuster decides by hand"| F
    E -->|"draft decision"| F
    F -->|"confirmed outcome"| S
    S -->|"no"| Z
    S -->|"yes"| H
    H -->|"approve or reject"| Z

    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
    classDef model fill:#ffedd5,stroke:#c2410c,stroke-width:3px,color:#431407
    classDef guard fill:#fef9c3,stroke:#a16207,stroke-width:3px,color:#422006
    classDef person fill:#dcfce7,stroke:#15803d,color:#052e16
    class A,X,B,C,E,S,Z,M code
    class D1,D2,D3,D4,D5 model
    style MAS fill:#fff7ed,stroke:#c2410c,stroke-dasharray:6 4,color:#431407
    class G1,G2 guard
    class F,H person
```

Every access attempt and confirmation is written to the audit log. The three specialist agents run in parallel.

## 2. Data flows, step by step

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
sequenceDiagram
    autonumber
    actor Adj as Adjuster
    actor Sr as Senior adjuster
    participant UI as Web app
    box rgb(219,234,254) Deterministic code on AWS
        participant API as API gateway
        participant Code as Pipeline
    end
    box rgb(255,237,213) Multi-agent judgment via OpenAI
        participant Cov as Coverage
        participant Fr as Fraud
        participant Inj as Injury and damage
        participant Dr as Drafting
        participant Ver as Verifier
    end
    box rgb(243,244,246) Client systems, synthetic data
        participant CMS as Claims
        participant PAS as Policy
        participant DMS as Documents
    end
    participant Log as Audit log

    Note over Adj,Log: ACCESS
    Adj->>UI: Claim ID
    UI->>API: Request and token
    API->>Log: User, action, resource, granted or denied
    alt Not entitled
        API-->>UI: 403, no claim data
    else Entitled
        API->>Code: User ID and claim ID

        Note over Code,DMS: GATHER
        Code->>CMS: Claim ID
        CMS-->>Code: Claim record
        Code->>PAS: Policy ID
        PAS-->>Code: Policy record
        Code->>DMS: Claim ID
        DMS-->>Code: Claim documents

        Code->>Code: Input guardrails (schema, size, injection screen)

        Note over Code,AI: RULES AND JUDGMENT
        alt Policy not in force on loss date
            Code->>Code: Deny by rule, cite the clause
        else Policy in force
            par Specialists in parallel
                Code->>Cov: Facts and untrusted document text
                Cov->>Code: Policy search query, at most 3
                Code-->>Cov: Clauses with IDs from the clause index
                Cov-->>Code: Coverage finding and clause IDs
            and
                Code->>Fr: Facts and untrusted document text
                Fr-->>Code: Inconsistencies and document IDs
            and
                Code->>Inj: Facts and untrusted document text
                Inj-->>Code: Injury and damage finding, document IDs
            end
            Code->>Dr: The three findings
            Dr-->>Code: Proposed outcome, reasoning, citations
            Code->>Ver: Draft and the cited text
            Ver-->>Code: Supported or unsupported claims
            Code->>Code: Output guardrails (schema, cited IDs, claim scope)
            opt Check fails, model error or timeout
                Code->>Code: Set MANUAL_REVIEW, decided_by fallback
            end
        end

        Note over UI,CMS: DECIDE
        Code->>Code: Apply precedence, compute payout, check approval limit
        Code->>CMS: Draft decision and idempotency key
        CMS-->>Code: Created or duplicate ignored
        Code-->>UI: Outcome, decided_by, reasoning, citations

        Note over Adj,Log: CONFIRM
        UI-->>Adj: Show draft and evidence
        Adj->>UI: Confirm or override
        UI->>API: Verdict and token
        API->>CMS: Confirmed outcome, after the same access check
        API->>Log: User, action, resource
        opt Approval paying over $2,000
            API-->>UI: Awaiting senior approval
            Sr->>UI: Approve or reject
            UI->>API: Second approval and token
            API->>CMS: Final outcome, approver must differ
            API->>Log: Senior user, action, resource
        end
    end
```

Agents never call each other. The code orchestrator passes typed findings between them, so every handover is logged and no agent can be talked out of running.

## 3. Supporting flows

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart LR
    W["Policy wording in Document Store"] -->|"clauses"| I["Indexer (code)"]
    I -->|"clause ID and text"| IDX[("Clause index")]
    IDX -->|"matching clauses"| T["Policy search tool"]
    AS[("Claim assignments")] -->|"claims per user"| ACC["Access check"]
    APP["Pipeline"] -->|"metrics, traces, logs"| CW[("CloudWatch")]
    CW -->|"error and latency alarm"| OPS["Operator"]
    ADJ["Adjuster overrides"] -->|"reviewed disagreements"| EV[("Evaluation cases")]
    EV -->|"test set"| CI["CI evaluation gate"]
    CI -->|"pass: push image"| ECR[("Container registry")]
    SEC[("Secrets store")] -->|"API key at start-up"| APP
```

The Agents SDK sends traces to OpenAI by default. That export is turned off, and traces go to CloudWatch.

## What is an agent, and what is not

A part is an agent only if it has to interpret language or choose its next step from what it reads.

| Part | Agent? | Reason |
|---|---|---|
| Access, gather, hard rules, routing | No | Fixed lookups and rules. A model could be steered by document text |
| Policy search | Tool of the coverage agent | Retrieval over wording only, at most 3 searches |
| Coverage | Yes | Interprets clause wording |
| Fraud | Yes | Finds contradictions across documents |
| Injury and damage | Yes | Reads injury and structural damage from free text |
| Drafting | Yes | Writes one reasoning from the findings. Code owns the precedence |
| Verifier | Yes | Checks that the cited text supports the reasoning, which code cannot |
| Orchestrator | No, code | Always runs every specialist |

## Guardrails

| Layer | Guardrail |
|---|---|
| Input | Schema and size limits; injection screening; document text treated as data |
| Tool | Search limited to policy wording, at most 3 calls; no client system tools |
| Output | Typed schema; cited IDs were retrieved; verifier confirms support; no other claim IDs; never approve on failure |
| Runtime | Timeout inside the 15-second target; turn and cost caps; switch to turn the model off |
| Human | Adjuster confirms everything; approvals over $2,000 need a second, senior adjuster |

Injection screening can miss things. The real protection is that code owns access, dates, money and approvals.

## Grounding

| Rule | Enforced by |
|---|---|
| Every cited clause exists and was retrieved for this claim | `grounding.py` |
| Every cited document belongs to this claim | `grounding.py` |
| Judgments and positive findings carry citations | `contracts.py` |
| The cited text supports the reasoning | Verifier agent |

The clause wording is in `policy_clauses.json`. Any failure sends the claim to `MANUAL_REVIEW`. Document citations name a document, not yet a passage.

## Observability

**Logs:** one audit record per call (`AuditRecord`), with no claim content. **Traces:** request ID, claim ID, agent, model, tokens, latency and result for each step. Document text and prompts are not logged.

| Metric | Proposed warning level |
|---|---|
| p95 latency per claim (the M5 alarm) | Over 15 s for 5 minutes |
| Error rate | Over 5% in 5 minutes |
| Call volume | Dashboard only |
| Manual review rate | Over 10% in a day |
| Citation or verifier failure rate | Over 2% in a day |
| Adjuster override rate | Over 15% in a week |
| Model cost per claim | Over $0.12 |
| Latency per agent | Dashboard only |
| Senior approvals waiting | Any older than 4 working hours |

## Where the boundary sits, and why

| Concern | Owner | Reason |
|---|---|---|
| Identity and access | Code, before any data is fetched | A refused user's claim never reaches memory or a prompt |
| Policy dates and status, deductible, loss ratio, payout | Code | Exact, repeatable, and cannot be changed by document text |
| What the wording covers, whether the story is consistent | Model, with citations | Needs reading across documents |
| Cited clause IDs | Checked by code against what was retrieved | Blocks invented citations |
| Final outcome | Licensed adjuster, plus a senior adjuster over $2,000 | The system only drafts |

## Rules for the outcome

- A policy that is lapsed, cancelled or not in force on the loss date is denied by code, with no model call.
- Otherwise the model runs, even for a likely total loss, so that fraud signals are not skipped.
- Precedence: fraud, then total loss or injury, then denial, then approval.
- If the model fails or cites an ID that was not retrieved, the result is `MANUAL_REVIEW`, marked `DETERMINISTIC_FALLBACK`.
- The $2,000 limit applies to the net payout of an approval, including an adjuster override to approve.

## Discarded alternatives

- **The model calls the client systems as tools.** Access would depend on the model choosing to check it.
- **One agent does everything.** A wrong decision could not be traced to coverage or to risk.
- **A supervisor agent that delegates through handoffs.** A model would decide which checks run.
- **Rules only.** Rules cannot read clause wording or spot contradictions between documents.
- **A research agent that gathers the file.** Fetching is a lookup by ID, and the model should not choose what to read.
- **A triage agent that picks the specialists.** It could skip the fraud check.
