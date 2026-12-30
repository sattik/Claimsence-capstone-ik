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
