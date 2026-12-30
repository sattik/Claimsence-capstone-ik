# ClaimSense AI: operator runbook

For someone running ClaimSense for the first time. All data is synthetic.

The service is one Lambda function in `us-east-1` with a public URL. Users sign in with Cognito, drafts are stored in DynamoDB, and logs, the dashboard and the alarm are in CloudWatch. The user list and the policy wording are **inside the container image**, so changing either means a new deployment.

## Before you start

You need the repository, Python 3.12 or later, Git, Podman, the AWS CLI v2, and an AWS profile named `claimsense` with rights to the resources below. Never put a password or API key in the repository, a chat or a ticket.

Run these once, from the repository root:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
podman machine start                                   # macOS; skip if it is already running
aws sts get-caller-identity --profile claimsense       # proves your access works
```

**Every command below is run from the repository root.**

| What | Name |
|---|---|
| Function | `claimsense` |
| Drafts table | `claimsense-drafts` |
| Log group | `/aws/lambda/claimsense` |
| Dashboard | `claimsense` |
| Alarm | `claimsense-failures` |
| Model key | secret `claimsense/anthropic-key` |

Service address: `aws lambda get-function-url-config --function-name claimsense --profile claimsense --region us-east-1 --query FunctionUrl --output text`

## Run and observe

**Deploy.** `MODEL=on ./deploy/deploy.sh`. It ends with `deployed <commit>, model on: <URL>`.

> Always type `MODEL=on`. Without it the deployment has the **model off**, and every claim that needs judgment goes to manual review.

The key secret must already exist; see "Deploy to AWS" in the [README](../README.md). Each drafted claim that uses the model costs about 5 US cents.

**After every deployment:**

1. Open the URL once. The first request on a new image can take about 40 seconds.
2. Sign in and draft one claim that shows **New** in the queue. It should say **Model judgment, checked by code** or **Decided by code rules**. Only the first proves the model works. A claim that already has a model draft returns the stored draft and tests nothing.

**Observe.** In the CloudWatch console (region `us-east-1`):

| Where | What to look for |
|---|---|
| Dashboards → `claimsense` | Error rate, call volume, p95 time, fallback rate, failures, alarm state. A warning triangle on a rate graph means there was no traffic |
| Alarms → `claimsense-failures` | In alarm after 2 or more failures within 5 minutes. **It sends no message: you have to look** |
| Log groups → `/aws/lambda/claimsense` | One `"log":"request"` line per request, and one audit record per access, granted or refused |

A failure is a server error, a crashed function, or a model step that did not work. A claim sent to manual review on purpose is not a failure.

**If the alarm fires:** open the dashboard, then the latest request lines. Look at `status` and `model_error`. If it started after a deployment, do procedure 2. If the model provider is the cause, rolling back will not help: adjusters decide by hand until it recovers, and nothing is approved in the meantime.

## Procedure 1: add a user

1. In `Milestone Week 4/users.json`, add one entry. The ID must be new.

   ```json
   "ADJ-103": {"role": "adjuster", "assigned_claims": ["CLM-002"]},
   ```

   | Role | Can | `assigned_claims` |
   |---|---|---|
   | `adjuster` | Read, draft and confirm the listed claims | The claim IDs |
   | `senior_adjuster` | Read and approve claims waiting for a second approval | `[]` |
   | `qa_lead` | Read the listed claims, nothing else | The claim IDs |

2. Check the file: `(cd "Milestone Week 4" && ../.venv/bin/python test_access.py)`. It must end without an error.
3. Get the change reviewed and merged: a branch and a pull request with `[skip ci]` in the title.
4. `git checkout main && git pull`, then `MODEL=on ./deploy/deploy.sh`. This creates the sign-in account.
5. `.venv/bin/python deploy/set_password.py ADJ-103`. The password is shown **once**. Hand it over privately.
6. **Verify:** sign in as the new user. The queue shows exactly the listed claims.

**To remove a user,** delete the entry and follow steps 2 to 4. The service then refuses that user's requests, even with a token issued earlier. To also stop new sign-ins, disable the user in Cognito → User pools → `claimsense`. Disabling in Cognito alone does not end a session already open.

## Procedure 2: roll back a deployment

Use this when the service started failing or behaving wrongly after a deployment.

1. List the images, newest first. The first line shows what is running now:

   ```bash
   ./deploy/rollback.sh
   ```

2. Choose the newest image from **before** the problem and run `./deploy/rollback.sh <commit>`.
3. **Verify:** draft a claim that shows **New**. It should be decided, not sent to manual review with a model failure.
4. Check that the alarm returns to OK. This takes a few minutes.
5. Write down the times and what happened.
6. Revert the bad change in Git by pull request, or the next deployment brings it back.

Know before you roll back:

- The older image also has the **older user list and policy wording**. A user added since then stops working, and a user removed since then works again.
- Model setting, memory, timeout and key are not changed.
- Drafts and confirmed verdicts are not changed.
- There is nothing to roll back to if only one image has been deployed.

## Procedure 3: escalate a flagged claim manually

Use this when you, the adjuster, think a claim needs the fraud unit (SIU) or a total loss or injury assessment, whatever the system recommended. Also use it for manual review and for files that carry a warning.

1. Sign in and open the claim. It must be assigned to you.
2. If it shows **New**, click **Draft a first decision**. You need a draft before you can record a verdict, even one that says manual review.
3. Read the claim file yourself.
4. Under **Your verdict**, choose **Refer: fraud investigation** or **Refer: total loss or injury**. Click **Confirm decision**.
5. **Verify:** the claim shows **Final** and your verdict.
6. **Tell the receiving team yourself,** with the claim ID and your reason. ClaimSense records the verdict but notifies nobody and does not store your reason.

| Situation | What to do |
|---|---|
| You already confirmed an approval and it shows **Awaiting senior** | Ask the senior adjuster to choose the referral under **Second approval** |
| The claim is already **Final** | It cannot be changed here. Record the referral in the claims system and tell the receiving team |
| The claim is not assigned to you | Ask the assigned adjuster, or have the assignment changed (procedure 1) |
| The service is down | Refer it through your normal process outside ClaimSense |

## Procedure 4: update the policy corpus

The clause wording is in `Milestone Week 2/policy_clauses.json`.

**Wording is not the rule.** Dates, total loss threshold, deductible and payout are computed by code (`Milestone Week 3/rules.py`) from the claim and policy records. Changing "75%" in a clause changes no calculation. A new rule needs a code change.

1. Edit the clause text and raise `corpus_version`. To add a clause, give it a new `clause_id`.
2. **Do not rename or delete** an existing `clause_id` without a developer: code, prompts and test cases refer to them.
3. Run the offline checks. They cost nothing:

   ```bash
   (cd "Milestone Week 2" && ../.venv/bin/python test_grounding.py)
   (cd "Milestone Week 3" && ../.venv/bin/python test_retrieval.py && ../.venv/bin/python test_pipeline.py)
   ```

4. Open a pull request. Offline checks cannot tell whether the model still reads the new wording correctly. Only the live evaluation can, and it runs when the change is merged into `main` (about 6 US dollars). **Get approval for that cost.** For a wording change, leave `[skip ci]` out of the title.
5. When the gate has passed: `git checkout main && git pull`, then `MODEL=on ./deploy/deploy.sh`.
6. **Verify:** draft a **New** claim that relies on the changed clause and read the reasoning.

**Existing drafts keep the old wording.** A stored draft is reused while the claim, policy and documents are unchanged. To redraft one, delete its item in DynamoDB → `claimsense-drafts`. This cannot be undone, so delete only items whose status is `DRAFT`, never a confirmed one.

## Other tasks

| Task | How |
|---|---|
| Reset a password | `.venv/bin/python deploy/set_password.py <USER>` |
| Sign-in stops working after about an hour | Sign out and sign in again; the token has expired |
| Stop all model spending | `./deploy/deploy.sh` (model off). Or revoke the key with the provider |
| Remove everything | `./deploy/teardown.sh`. **Permanent:** it deletes the drafts, users, logs, images and key secret |

Do not run `deploy/two_user_test_aws.py` on a service in use: it resets the test users' passwords and deletes the draft for CLM-018.
