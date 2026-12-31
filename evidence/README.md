# Evidence

## Milestone 5, incident drill (2026-12-30 UTC)

[m5-incident-drill.md](m5-incident-drill.md): the one-page incident report, with times taken from the service log and the alarm history.

Console screenshots, with the account bar cropped off. Times are UTC.

**Dashboard after the drill:** error rate, call volume, p95 time, fallback rate (100% while the fault was live), failures and the alarm. The warning triangle on the two rate graphs marks periods with no traffic, where there is nothing to divide by.

![Dashboard](screenshots/m5-7-dashboard.png)

**Alarm history:** OK, then In alarm at 02:09:18 when the two drill claims failed, then OK again at 02:14:18 after the rollback.

![Alarm history](screenshots/m5-6-alarm-history.png)

**Alarm definition:** two or more failures within 5 minutes.

![Alarm graph and settings](screenshots/m5-6-alarm-graph.png)

**Audit records, granted and denied:** CloudWatch Logs Insights on `/aws/lambda/claimsense`. ADJ-101 asked for CLM-003, which is assigned to another adjuster, and was refused with `NOT_ASSIGNED`. Query:

```
fields @timestamp, user_id, action, resource, result, reason
| filter ispresent(result)
| sort @timestamp desc
| limit 20
```

![Audit records](screenshots/m5-8-audit-records.png)

**Running service:** the adjuster page, signed in as ADJ-101. Only that adjuster's claims are listed.

![Claims queue](screenshots/m5-9-claims-queue.png)

**Lambda function:** `claimsense` with its function URL, running the image tagged `0a0d51d` on arm64. Later commits, including the one tagged `final`, change only documents and screenshots, so the application code is the same.

![Lambda function](screenshots/m5-10-lambda.png)

**Container registry:** the `claimsense` repository with its images tagged by commit: `0a0d51d` (running), and `6cae2fe` and `c2f564a` (earlier ones, available for rollback).

![Container registry](screenshots/m5-11-ecr.png)

## Milestone 5, CI run on the submitted commit

[Run 52681963482](https://github.com/sattik/Claimsence-capstone-ik/actions/runs/52681963482) on `0f955eb`, the commit tagged `final`. The browser bookmarks bar is cut out of these three images. The gate passed 148 of 150; one of the two failed cases is the known payout bug ([KI-1](../KNOWN_ISSUES.md)).

**Run list:** CI #19 passed on `main` at commit `0f955eb`.

![CI run list](screenshots/m5-12-ci-runs.png)

**Live evaluation gate:** the job succeeded, with all three jobs of the run shown as passed.

![Evaluation gate job](screenshots/m5-13-ci-gate.png)

**Image push:** runs only after the gate passes, and succeeded.

![Image push job](screenshots/m5-14-ci-push.png)

## Milestone 4, access control and audit (deployed to us-east-1 on 2026-12-29, then torn down)

Account numbers are redacted. The function URL and pool shown here no longer exist.

| File | What it shows |
|---|---|
| [m4-two-user-access-aws.md](m4-two-user-access-aws.md) | Requests, responses and CloudWatch audit records from the live service |
| [m4-two-user-access-local.md](m4-two-user-access-local.md) | The same two-user test run locally |
| [m4-aws-resources.md](m4-aws-resources.md) | The deployed resources, read with the AWS CLI |
| [m4-dynamodb-draft.md](m4-dynamodb-draft.md) | The stored draft in full after the second approval |

## Console screenshots

**Lambda:** the function, its public URL and the container image it runs.

![Lambda function](screenshots/1-lambda-function.png)

**CloudWatch:** audit records, granted and denied, with user, action and resource. The test ran twice, so the calls appear for both runs.

![Audit 1](screenshots/2-cloudwatch-audit-1.png)
![Audit 2](screenshots/2-cloudwatch-audit-2.png)
![Audit 3](screenshots/2-cloudwatch-audit-3.png)
![Audit 4](screenshots/2-cloudwatch-audit-4.png)
![Audit 5](screenshots/2-cloudwatch-audit-5.png)
![Audit 6](screenshots/2-cloudwatch-audit-6.png)
![Audit 7](screenshots/2-cloudwatch-audit-7.png)

**ECR:** the image pushed for this deployment, tagged with its commit.

![ECR image](screenshots/3-ecr-image.png)

**DynamoDB:** the draft for CLM-018 at version 3.

![DynamoDB draft](screenshots/4-dynamodb-draft.png)

**Cognito:** the five test users. QA-301 shows "Force change password" because the live test never signed in as that user.

![Cognito users](screenshots/5-cognito-users.png)
