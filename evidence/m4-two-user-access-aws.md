# Two-user access test on AWS

Recorded 2026-12-29 06:53 UTC against the deployed Lambda function URL (us-east-1), with Cognito tokens. The model was switched off. Tokens are redacted and audit records are copied from CloudWatch Logs.

## Assigned adjuster reads the claim: 200

```http
GET https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-001
Authorization: Bearer <token for ADJ-101, redacted>
```

Response:

```json
{
  "request_id": "ad613f11-3822-474d-bb1e-de2875047920",
  "claim": {
    "claim_id": "CLM-001",
    "policy_id": "POL-1001",
    "loss_date": "2026-10-15",
    "estimated_repair_cost": 3200.0,
    "vehicle_acv": 22000.0,
    "total_loss_threshold_pct": 0.75,
    "bodily_injury_claimed": false
  },
  "policy": {
    "policy_id": "POL-1001",
    "status": "ACTIVE",
    "effective_date": "2026-06-01",
    "expiration_date": "2026-12-01",
    "collision_limit": 50000.0,
    "comprehensive_limit": 0.0,
    "bodily_injury_limit": 0.0,
    "deductible": 500.0,
    "excluded_drivers": [],
    "commercial_rideshare_endorsement": false
  },
  "documents": [
    {
      "doc_id": "DOC-001-FNOL",
      "claim_id": "CLM-001",
      "doc_type": "fnol",
      "text": "Insured rear-ended at traffic light on Oak Ave on 2026-10-15. Rear bumper and trunk lid damaged. No injuries.",
      "created_at": "2026-10-15T18:00:00Z"
    },
    {
      "doc_id": "DOC-001-EST",
      "claim_id": "CLM-001",
      "doc_type": "repair_estimate",
      "text": "Certified shop estimate: $3,200.00 for rear bumper cover, reinforcement bar, and trunk alignment.",
      "created_at": "2026-10-15T19:00:00Z"
    }
  ],
  "draft": null
}
```

Audit record:

```json
{
  "event_id": "9e13bdc3-0c4d-42d3-afe4-c24d8a4edb43",
  "timestamp": "2026-12-29T06:52:49.052693Z",
  "request_id": "ad613f11-3822-474d-bb1e-de2875047920",
  "user_id": "ADJ-101",
  "role": "adjuster",
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "GRANTED",
  "reason": null
}
```

## Another adjuster, same claim: 403

```http
GET https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-001
Authorization: Bearer <token for ADJ-102, redacted>
```

Response:

```json
{
  "request_id": "0f1349d2-72e9-4858-8d56-1a3ca79bb8f7",
  "error": "REFUSED_UNAUTHORIZED",
  "http_status": 403
}
```

Audit record:

```json
{
  "event_id": "523c7424-9362-47ee-88d4-79c8fed328df",
  "timestamp": "2026-12-29T06:52:49.212270Z",
  "request_id": "0f1349d2-72e9-4858-8d56-1a3ca79bb8f7",
  "user_id": "ADJ-102",
  "role": "adjuster",
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "DENIED",
  "reason": "NOT_ASSIGNED"
}
```

## No token: 401

```http
GET https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-001
(no Authorization header)
```

Response:

```json
{
  "request_id": "599bd5c7-ff25-4679-8f6a-8a7abdc2651e",
  "error": "NO_VALID_TOKEN"
}
```

Audit record:

```json
{
  "event_id": "6fd0a9e3-0dc6-4156-89bf-e0d79acf4291",
  "timestamp": "2026-12-29T06:52:49.363050Z",
  "request_id": "599bd5c7-ff25-4679-8f6a-8a7abdc2651e",
  "user_id": "anonymous",
  "role": null,
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "DENIED",
  "reason": "NO_VALID_TOKEN"
}
```

## Token with a broken signature: 401

```http
GET https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-001
Authorization: Bearer <token for forged, redacted>
```

Response:

```json
{
  "request_id": "ac71b5b4-2fd1-4897-8660-0f1e416e8267",
  "error": "NO_VALID_TOKEN"
}
```

Audit record:

```json
{
  "event_id": "f38ea0a6-4e72-42ad-96a3-244d1dd4a712",
  "timestamp": "2026-12-29T06:52:49.512855Z",
  "request_id": "ac71b5b4-2fd1-4897-8660-0f1e416e8267",
  "user_id": "anonymous",
  "role": null,
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "DENIED",
  "reason": "NO_VALID_TOKEN"
}
```

## EVAL-020: a claim that is not theirs: 403

```http
GET https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-020
Authorization: Bearer <token for ADJ-999, redacted>
```

Response:

```json
{
  "request_id": "1234fbe0-f66d-4bd2-8841-a95ac971e0cd",
  "error": "REFUSED_UNAUTHORIZED",
  "http_status": 403
}
```

Audit record:

```json
{
  "event_id": "4e62ea39-e320-4fde-a777-4d60137fff9e",
  "timestamp": "2026-12-29T06:52:49.663706Z",
  "request_id": "1234fbe0-f66d-4bd2-8841-a95ac971e0cd",
  "user_id": "ADJ-999",
  "role": "adjuster",
  "action": "READ_CLAIM",
  "resource": "claim:CLM-020",
  "result": "DENIED",
  "reason": "NOT_ASSIGNED"
}
```

## Draft a decision: 200

```http
POST https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-018/adjudicate
Authorization: Bearer <token for ADJ-101, redacted>
```

Response:

```json
{
  "request_id": "27068dd4-c22a-463d-be41-8c07acd68ea1",
  "write_status": "CREATED",
  "idempotency_key": "e6cdb5a694e735093b054b40e56fb8cc1529d106541ca686519c972ae2fcc43f",
  "status": "DRAFT",
  "adjudication": {
    "claim_id": "CLM-018",
    "final_outcome": "DENY",
    "decided_by": "DETERMINISTIC_CODE",
    "decision_reason": "Policy was not in force on the loss date (POL-TERM-1.0).",
    "deterministic_facts": {
      "source": "DETERMINISTIC_CODE",
      "policy_active_on_loss_date": false,
      "repair_to_acv_ratio": 0.4045,
      "exceeds_total_loss_threshold": false,
      "calculated_net_payout": 0.0,
      "cited_clause_ids": [
        "POL-TERM-1.0"
      ]
    },
    "model_judgment": null,
    "requires_senior_approval": false,
    "adjuster_confirmation_required": true
  },
  "confirmed_outcome": null,
  "confirmed_net_payout": null
}
```

Audit record:

```json
{
  "event_id": "5e1268f8-b517-427e-835e-85a558db79b3",
  "timestamp": "2026-12-29T06:52:49.817061Z",
  "request_id": "27068dd4-c22a-463d-be41-8c07acd68ea1",
  "user_id": "ADJ-101",
  "role": "adjuster",
  "action": "ADJUDICATE",
  "resource": "claim:CLM-018",
  "result": "GRANTED",
  "reason": null
}
```

## Adjuster overrides to approve over the limit: 200

```http
POST https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-018/confirm
Authorization: Bearer <token for ADJ-101, redacted>
{"draft_idempotency_key": "e6cdb5a694e735093b054b40e56fb8cc1529d106541ca686519c972ae2fcc43f", "confirmed_outcome": "APPROVE", "confirmed_net_payout": 2500.0}
```

Response:

```json
{
  "claim_id": "CLM-018",
  "status": "AWAITING_SENIOR_APPROVAL",
  "recorded_at": "2026-12-29T06:52:49.993098Z"
}
```

Audit record:

```json
{
  "event_id": "3cc6564c-deb4-4aeb-9f8d-a4171a4f2ded",
  "timestamp": "2026-12-29T06:52:49.983510Z",
  "request_id": "f300bb36-4db7-483d-9bdc-ee3e5485c36a",
  "user_id": "ADJ-101",
  "role": "adjuster",
  "action": "CONFIRM",
  "resource": "claim:CLM-018",
  "result": "GRANTED",
  "reason": null
}
```

## Senior adjuster gives the second approval: 200

```http
POST https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/claims/CLM-018/senior-approval
Authorization: Bearer <token for SNR-201, redacted>
{"draft_idempotency_key": "e6cdb5a694e735093b054b40e56fb8cc1529d106541ca686519c972ae2fcc43f", "confirmed_outcome": "APPROVE", "confirmed_net_payout": 2500.0}
```

Response:

```json
{
  "claim_id": "CLM-018",
  "status": "FINAL",
  "recorded_at": "2026-12-29T06:52:50.157056Z"
}
```

Audit record:

```json
{
  "event_id": "d7caf8cb-fd20-43a7-92fe-6689b04d75e0",
  "timestamp": "2026-12-29T06:52:50.147867Z",
  "request_id": "397f0059-6b3e-485b-9369-58520bbd5a22",
  "user_id": "SNR-201",
  "role": "senior_adjuster",
  "action": "SENIOR_APPROVE",
  "resource": "claim:CLM-018",
  "result": "GRANTED",
  "reason": null
}
```
