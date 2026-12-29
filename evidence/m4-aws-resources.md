# Deployed resources (us-east-1), account ID redacted

Read with the AWS CLI on 2026-12-29 06:53 UTC, image `571ab95`.

## Lambda function

```json
{
    "Name": "claimsense",
    "PackageType": "Image",
    "Arch": [
        "arm64"
    ],
    "Memory": 1024,
    "Timeout": 60,
    "State": "Active",
    "Role": "arn:aws:iam::<account>:role/claimsense-lambda",
    "Env": {
        "CLAIMSENSE_COGNITO_POOL": "us-east-1_c4t1OsBlC",
        "CLAIMSENSE_COGNITO_CLIENT": "66ht9l7lolv15ar3tbafur7ne9",
        "CLAIMSENSE_JUDGE": "off",
        "CLAIMSENSE_DRAFTS_TABLE": "claimsense-drafts"
    }
}
```

## Function URL

```json
{
    "Url": "https://r3fh7cmipjsdkjtdd6xcend4em0xoxvn.lambda-url.us-east-1.on.aws/",
    "AuthType": "NONE"
}
```

## Container image

```json
[
    {
        "Tags": [
            "571ab95"
        ],
        "Bytes": 197219241,
        "Pushed": "2026-12-29T00:51:13.813000-06:00"
    }
]
```

## DynamoDB table

```json
{
    "Name": "claimsense-drafts",
    "Status": "ACTIVE",
    "Billing": "PAY_PER_REQUEST"
}
```

## Cognito users

```json
[
    "SNR-201",
    "ADJ-101",
    "QA-301",
    "ADJ-102",
    "ADJ-999"
]
```

## Log group

```json
[
    {
        "Name": "/aws/lambda/claimsense",
        "RetentionDays": 30
    }
]
```

## Lambda role policy

```json
[
    {
        "Effect": "Allow",
        "Action": [
            "dynamodb:GetItem",
            "dynamodb:PutItem"
        ],
        "Resource": "arn:aws:dynamodb:us-east-1:<account>:table/claimsense-drafts"
    },
    {
        "Effect": "Allow",
        "Action": [
            "logs:CreateLogStream",
            "logs:PutLogEvents"
        ],
        "Resource": "arn:aws:logs:us-east-1:<account>:log-group:/aws/lambda/claimsense:*"
    }
]
```
