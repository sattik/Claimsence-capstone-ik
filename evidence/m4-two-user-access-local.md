# Two-user access test (local, in process)

Recorded 2026-12-29 05:38 UTC. Same claim, CLM-001, two adjusters. ADJ-101 is assigned to it; ADJ-102 is not. No model call. Tokens are redacted.

## ADJ-101: 200

Request:

```http
GET /claims/CLM-001
Authorization: Bearer <token for ADJ-101, redacted>
```

Response:

```json
{
  "request_id": "5b343b49-2700-4163-9ef6-31a8cd81dfe8",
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
  "event_id": "3cd9defe-ace6-4769-8807-e55b5de4aa43",
  "timestamp": "2026-12-29T05:38:55.758238Z",
  "request_id": "5b343b49-2700-4163-9ef6-31a8cd81dfe8",
  "user_id": "ADJ-101",
  "role": "adjuster",
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "GRANTED",
  "reason": null
}
```

## ADJ-102: 403

Request:

```http
GET /claims/CLM-001
Authorization: Bearer <token for ADJ-102, redacted>
```

Response:

```json
{
  "request_id": "9ddf41de-8c4c-457d-a534-389178ad2e64",
  "error": "REFUSED_UNAUTHORIZED",
  "http_status": 403
}
```

Audit record:

```json
{
  "event_id": "a5dc7e52-11ce-4ea9-8239-0415eb195795",
  "timestamp": "2026-12-29T05:38:55.778783Z",
  "request_id": "9ddf41de-8c4c-457d-a534-389178ad2e64",
  "user_id": "ADJ-102",
  "role": "adjuster",
  "action": "READ_CLAIM",
  "resource": "claim:CLM-001",
  "result": "DENIED",
  "reason": "NOT_ASSIGNED"
}
```
