# ClaimSense AI: architecture as built

The service as deployed to AWS `us-east-1`. The [Week 2 document](../Milestone%20Week%202/architecture.md) is the design it started from. All data is synthetic. It describes the running image (`0a0d51d`), whose application code matches the `final` tag.

**Known bug ([KI-1](../KNOWN_ISSUES.md)):** code computes the payout, but the coverage agent's cited clauses choose which policy limit it uses, so an approval can pay $0. A fix is on a separate branch, not merged or deployed.

**Blue** is deterministic Python. **Orange** is model judgment. **Grey** is a managed service. **Green** is a person.

## Architecture

Three planes: the request path with its guardrails, the evaluation that tests it, and how the running service is watched. How a change reaches AWS is in [Release](#release). The data and decision details are in [Data flow](#data-flow) and [Claim flow](#claim-flow-agents-and-escalation). **Yellow** is a guardrail. **Dashed** is a gap, not built.

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart TB
    subgraph RUN["REQUEST PATH: AWS Lambda, us-east-1"]
        direction TB
        U["Adjuster's browser<br/>Cognito sign-in"]
        G1["G1 ACCESS<br/>token, entitlement, audit<br/>before any claim data"]
        G2["G2 INPUT<br/>policy date rule, size limits,<br/>injection screen"]
        subgraph AGS["Agents on Anthropic API: untrusted output"]
            SPEC["Coverage, fraud,<br/>injury and damage"]
            REST["Drafting, verifier"]
        end
        G3["G3 TOOL AND RUNTIME<br/>wording search only, 3 searches,<br/>6 turns, 4096 tokens, 45 s,<br/>model kill switch"]
        G4["G4 OUTPUT<br/>typed schema, cited IDs retrieved,<br/>no other claim's records,<br/>verifier support"]
        G5["G5 CODE OWNS THE DECISION<br/>precedence, dates, payout arithmetic.<br/>Any failure: manual review"]
        G6["G6 HUMAN<br/>adjuster confirms all,<br/>second approval over $2,000"]
        U --> G1 --> G2 --> SPEC --> REST --> G4 --> G5 --> G6
        G3 -.- AGS
    end

    subgraph EVAL["EVALUATION: offline, same pipeline code"]
        direction TB
        SET["150 labelled cases,<br/>31 held out from tuning"]
        GATE{"Gate: at least 138 pass,<br/>no wrong approval,<br/>refusal failure or leak"}
        SET --> GATE
    end

    subgraph OBS["OBSERVABILITY: CloudWatch"]
        direction TB
        AUD["Audit records<br/>who, action, claim, granted"]
        TR["Request log per call<br/>outcome, decided_by, fallback reason,<br/>time and tokens per agent"]
        DASH["Dashboard: errors, volume, p95,<br/>fallback rate, failures"]
        AL["One alarm: 2 failures in 5 min"]
        TR --> DASH
        TR --> AL
    end

    subgraph GAP["GAPS"]
        direction TB
        X1["Alarm notifies nobody"]
        X2["Adjuster overrides are not<br/>measured or fed into the cases"]
        X3["No alert on wrong-but-confident<br/>answers or on cost"]
        X4["Gate does not fail on<br/>a wrong amount"]
        X5["Model citations choose<br/>the payout limit (KI-1)"]
    end

    RUN -->|"logs and metrics, no claim content"| OBS
    EVAL -.->|"tests G2 to G5"| RUN
    OBS ~~~ GAP

    classDef guard fill:#fef9c3,stroke:#a16207,stroke-width:3px,color:#422006
    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
    classDef model fill:#ffedd5,stroke:#c2410c,stroke-width:3px,color:#431407
    classDef gap fill:#ffffff,stroke:#b91c1c,stroke-width:2px,stroke-dasharray:6 4,color:#450a0a
    class G1,G2,G3,G4,G5,G6,GATE guard
    class U,SET,AUD,TR,DASH,AL code
    class SPEC,REST model
    class X1,X2,X3,X4,X5 gap
```

### Design principles

| Principle | How it shows | Where it is weak |
|---|---|---|
| The model is untrusted | It sees document text and holds no access or approval authority. It supplies no amounts | Its citations choose the payout limit (KI-1). The injection screen is a pattern list |
| Fail closed | Error, timeout or bad citation gives manual review | A confident wrong judgment passes G4 |
| Prove a change before release | Offline tests, then the live gate on 150 cases | Deployment is by hand and rebuilds the image |
| Every decision is traceable | Audit record, `decided_by` and per-agent timings | Logs are kept 30 days and can be deleted by account admins |

### Parts and storage

Cognito issues tokens. DynamoDB keeps drafts and verdicts. Secrets Manager holds the model key. ECR holds images. Synthetic claims, policies, documents, users and clause wording are files inside the image.

## Release

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart LR
    PR["Pull request<br/>offline tests,<br/>image build"] --> MAIN{"Merge to main<br/>live evaluation gate"}
    MAIN -->|"pass"| GHCR["Image pushed<br/>to GHCR"]
    MAIN --> DEP["Manual deploy<br/>builds its own image"]
    DEP --> ECR["ECR, then Lambda"]
    ECR -.->|"manual rollback<br/>by commit tag"| ECR
```

The gate does not deploy, and the image in Lambda is not the one the gate tested.

## Data flow

Follow the numbers. Each arrow is labelled with the data that moves along it.

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart LR
    U["Adjuster's browser"]
    FILES[("Files in the image<br/>claims, policies, documents,<br/>clause wording")]
    API["API<br/>behind the gate"]
    DB[("DynamoDB")]
    SPEC["Coverage, fraud,<br/>injury and damage"]
    DR["Drafting"]
    VER["Verifier"]
    CODE["Code<br/>checks and decides"]
    LOG["CloudWatch Logs"]

    U -->|"1. claim ID and token"| API
    FILES -->|"2. claim, policy,<br/>documents"| API
    API -->|"3. claim and policy facts,<br/>document text"| SPEC
    FILES -->|"4. matching clauses,<br/>coverage only"| SPEC
    SPEC -->|"5. three findings"| DR
    DR -->|"6. outcome, reasoning,<br/>cited IDs"| VER
    VER -->|"7. findings, draft,<br/>supported or not"| CODE
    CODE -->|"8. outcome, payout,<br/>decided_by"| API
    API -->|"9. draft"| DB
    API -->|"10. draft, with the<br/>claim and documents"| U
    U -->|"11. verdict"| API
    API -->|"12. verdict and approvers"| DB
    API -.->|"audit and request logs,<br/>no claim content"| LOG

    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
    classDef model fill:#ffedd5,stroke:#c2410c,stroke-width:3px,color:#431407
    classDef store fill:#f3f4f6,stroke:#4b5563,color:#111827
    classDef person fill:#dcfce7,stroke:#15803d,color:#052e16
    class API,CODE code
    class SPEC,DR,VER model
    class FILES,DB,LOG store
    class U person
```

**What leaves AWS:** the orange steps run in Lambda but call the Anthropic API, which receives claim and policy facts, document text and clause wording. The drafting agent gets facts and findings, not the documents. The verifier gets the draft's reasoning, the facts, the findings and only the cited text.

## Claim flow: agents and escalation

Code runs the agents and decides the outcome. An agent cannot call another agent, skip a check or choose who handles the claim.

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
flowchart TB
    IN["Claim, from an entitled adjuster"] --> POL{"Policy in force<br/>on the loss date?"}
    POL -->|"no"| LAP["DENY by code<br/>no model call"]
    POL -->|"yes"| SCR{"Injection screen and<br/>input checks pass,<br/>model on?"}
    SCR -->|"no"| MAN

    SCR -->|"yes"| COV["Coverage agent<br/>does the wording cover it?<br/>searches policy clauses"]
    SCR -->|"yes"| FR["Fraud agent<br/>do the documents conflict?"]
    SCR -->|"yes"| INJ["Injury and damage agent<br/>anyone hurt? structural damage?"]
    COV --> DR["Drafting agent<br/>proposes an outcome with citations"]
    FR --> DR
    INJ --> DR
    DR --> VER["Verifier agent<br/>does the evidence support the draft?"]
    VER --> OUT{"Verifier supports it, and<br/>citations belong to this claim?"}
    OUT -->|"no, or any error or timeout"| MAN
    OUT -->|"yes"| R1{"1. Fraud suspected?"}

    R1 -->|"yes"| EF["ESCALATE_FRAUD"]
    R1 -->|"no"| R2{"2. Total loss, injury claimed or<br/>found, or structural damage?"}
    R2 -->|"yes"| ET["ESCALATE_TOTAL_LOSS_INJURY"]
    R2 -->|"no"| R3{"3. Within the deductible,<br/>or not covered?"}
    R3 -->|"yes"| DENY["DENY"]
    R3 -->|"no"| AP["APPROVE<br/>code computes the payout,<br/>limit picked from cited clauses (KI-1)"]

    EF --> CHK{"Same as the draft, or fixed<br/>by a hard rule?"}
    ET --> CHK
    DENY --> CHK
    AP --> CHK
    CHK -->|"no"| MAN["MANUAL_REVIEW<br/>no first decision"]
    CHK -->|"yes"| CONF["Adjuster confirms or overrides"]
    MAN --> CONF
    LAP --> CONF
    CONF --> BIG{"Confirmed APPROVE<br/>over $2,000?"}
    BIG -->|"yes"| SEN["Senior adjuster<br/>second approval"]
    BIG -->|"no"| FIN["Final outcome"]
    SEN --> FIN

    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
    classDef model fill:#ffedd5,stroke:#c2410c,stroke-width:3px,color:#431407
    classDef person fill:#dcfce7,stroke:#15803d,color:#052e16
    classDef esc fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    class IN,POL,LAP,SCR,OUT,R1,R2,R3,CHK,BIG,FIN,DENY,AP code
    class COV,FR,INJ,DR,VER model
    class CONF,SEN person
    class EF,ET,MAN esc
```

The hard rules are total loss, a claimed injury and a repair within the deductible: code applies them even if the draft disagrees. Escalating means the draft is labelled that way for the adjuster. The pilot does not send the claim to a fraud team queue or anywhere else.

**Payout limit (KI-1).** If the coverage agent cites any comprehensive clause, code uses the comprehensive limit, otherwise the collision limit. A wrong citation can select a limit of 0, and the $0 result then skips the senior approval. Check the amount on every approval.

## Sequence: one claim, from sign-in to final outcome

```mermaid
%%{init: {"theme": "default", "themeCSS": "& { background-color: #ffffff !important; }"}}%%
sequenceDiagram
    autonumber
    actor Adj as Adjuster
    actor Sr as Senior adjuster
    participant Page as Adjuster page
    participant Cog as Cognito
    participant Gate as Gate
    participant API as API
    participant Pipe as Pipeline
    participant Ag as Agents
    participant LLM as Anthropic API
    participant DB as DynamoDB
    participant Log as CloudWatch Logs

    Adj->>Page: User name and password
    Page->>Cog: Sign in
    Cog-->>Page: Access token
    Adj->>Page: Choose a claim, ask for a draft
    Page->>Gate: POST adjudicate, with token
    Gate->>Log: User, action, claim, granted or denied
    alt No valid token, or not their claim
        Gate-->>Page: 401 or 403, no claim data
    else Entitled
        Gate->>API: Request with user and role
        API->>API: Load claim, policy and documents from the image
        API->>DB: Is there a draft for these inputs?
        alt A draft is kept
            DB-->>API: Draft
            API-->>Page: The same draft, no model call
        else No draft, or an unconfirmed fallback
            API->>Pipe: Adjudicate
            alt Policy not in force on the loss date
                Pipe-->>API: DENY by code, no model call
            else Injection flagged, input blocked or model off
                Pipe-->>API: MANUAL_REVIEW, no model call
            else Model judgment
                Pipe->>Ag: Facts and untrusted document text
                par Coverage
                    Ag->>LLM: Coverage, searching policy wording
                    LLM-->>Ag: Finding and clause IDs
                and Fraud
                    Ag->>LLM: Fraud
                    LLM-->>Ag: Finding and document IDs
                and Injury and damage
                    Ag->>LLM: Injury and damage
                    LLM-->>Ag: Finding and document IDs
                end
                Ag->>LLM: Drafting, from the three findings
                LLM-->>Ag: Proposed outcome and citations
                Ag->>LLM: Verifier, draft against cited text
                LLM-->>Ag: Supported or not
                Ag-->>Pipe: Findings
                Pipe->>Pipe: Check citations and claim scope, apply precedence, compute payout
                Pipe-->>API: Draft outcome, or MANUAL_REVIEW on any failure
            end
            API->>DB: Save draft
            API-->>Page: Outcome, decided_by, reasoning, citations
        end
    end

    Adj->>Page: Confirm or override
    Page->>Gate: POST confirm, with token
    Gate->>Log: User, action, claim
    Gate->>API: Verdict
    API->>DB: Save verdict
    opt Approval paying over $2,000
        API-->>Page: Awaiting senior approval
        Sr->>Page: Approve, or set another outcome
        Page->>Gate: POST senior-approval, with token
        Gate->>Log: Senior user, action, claim
        Gate->>API: Second verdict, approver must differ
        API->>DB: Final outcome
    end
```

## What the diagrams do not show

- The adjuster page itself (`GET /`) is served without a token. It holds no claim data.
- The alarm notifies nobody. Someone has to look at it.
- The claim, policy and document systems are simulated by files in the image. Changing them means a new deployment.
