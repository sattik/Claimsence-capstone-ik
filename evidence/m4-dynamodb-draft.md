# The stored draft for CLM-018 (DynamoDB item)

Read with the AWS CLI; the table view in the console cuts the text off (screenshots/4-dynamodb-draft.png).

Version 3: one write each for the draft, the confirmation and the second approval.

```json
{
  "key": "e6cdb5a694e735093b054b40e56fb8cc1529d106541ca686519c972ae2fcc43f",
  "response": {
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
  "status": "FINAL",
  "first_approver": "ADJ-101",
  "senior_approver": "SNR-201",
  "outcome": "APPROVE",
  "payout": 2500.0,
  "version": 3
}
```
