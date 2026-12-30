#!/usr/bin/env bash
# Deploy the service and the adjuster page. Safe to run again. Needs podman and the AWS CLI.
#   ./deploy/deploy.sh               model off: nothing calls a model, no key needed
#   MODEL=on ./deploy/deploy.sh      model on: every new adjudication is charged to the key in Secrets Manager
# This script never reads or uploads a key. Create the secret yourself, with a separate low-limit key (ADR-016).
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/common.sh
TAGS_KV="Key=project,Value=$NAME"

MODEL="${MODEL:-off}"
[ "$MODEL" = on ] || [ "$MODEL" = off ] || { echo "MODEL must be on or off"; exit 1; }
SECRET_ARN=""
if [ "$MODEL" = on ]; then
  SECRET_ARN=$(aws secretsmanager describe-secret --secret-id $SECRET --query ARN --output text) ||
    { echo "create the secret $SECRET first (see README)"; exit 1; }
fi

echo "== image"
aws ecr describe-repositories --repository-names $NAME >/dev/null 2>&1 ||
  aws ecr create-repository --repository-name $NAME --tags $TAGS_KV >/dev/null
podman build -q --platform linux/arm64 -t claimsense:dev . >/dev/null
podman build -q --platform linux/arm64 -t claimsense:lambda -f deploy/Dockerfile.lambda . >/dev/null
aws ecr get-login-password | podman login --username AWS --password-stdin "$REGISTRY" >/dev/null
TAG=$(git rev-parse --short HEAD)
# Uncommitted work gets its own tag, so it never replaces the image of a commit you may roll back to.
[ -z "$(git status --porcelain)" ] || TAG="$TAG-dirty-$(date +%H%M%S)"
IMAGE="$REGISTRY/$NAME:$TAG"
podman push -q --format v2s2 claimsense:lambda "docker://$IMAGE"   # Lambda rejects OCI manifests

echo "== table, log group, users"
if ! aws dynamodb describe-table --table-name $TABLE >/dev/null 2>&1; then
  aws dynamodb create-table --table-name $TABLE --billing-mode PAY_PER_REQUEST --tags $TAGS_KV \
    --attribute-definitions AttributeName=claim_id,AttributeType=S \
    --key-schema AttributeName=claim_id,KeyType=HASH >/dev/null
  aws dynamodb wait table-exists --table-name $TABLE
fi
aws logs create-log-group --log-group-name $LOG_GROUP --tags project=$NAME 2>/dev/null || true
aws logs put-retention-policy --log-group-name $LOG_GROUP --retention-in-days 30

POOL=$(pool_id)
if [ "$POOL" = "None" ]; then
  POOL=$(aws cognito-idp create-user-pool --pool-name $NAME --user-pool-tags project=$NAME \
    --admin-create-user-config AllowAdminCreateUserOnly=true --query UserPool.Id --output text)
fi
CLIENT=$(aws cognito-idp list-user-pool-clients --user-pool-id "$POOL" --query "UserPoolClients[?ClientName=='$NAME'].ClientId | [0]" --output text)
if [ "$CLIENT" = "None" ]; then
  CLIENT=$(aws cognito-idp create-user-pool-client --user-pool-id "$POOL" --client-name $NAME --no-generate-secret \
    --query UserPoolClient.ClientId --output text)
fi
# The page signs in with a user name and password; the two-user test uses the admin flow.
aws cognito-idp update-user-pool-client --user-pool-id "$POOL" --client-id "$CLIENT" --prevent-user-existence-errors ENABLED \
  --explicit-auth-flows ALLOW_USER_PASSWORD_AUTH ALLOW_ADMIN_USER_PASSWORD_AUTH ALLOW_REFRESH_TOKEN_AUTH >/dev/null
for user in $(python3 -c 'import json; print(*json.load(open("Milestone Week 4/users.json")))'); do
  aws cognito-idp admin-get-user --user-pool-id "$POOL" --username "$user" >/dev/null 2>&1 ||
    aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$user" --message-action SUPPRESS >/dev/null
done

echo "== role"
if ! aws iam get-role --role-name $ROLE >/dev/null 2>&1; then
  aws iam create-role --role-name $ROLE --tags $TAGS_KV --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
fi
SECRET_STATEMENT=""
[ "$MODEL" = on ] && SECRET_STATEMENT=",{\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"$SECRET_ARN\"}"
aws iam put-role-policy --role-name $ROLE --policy-name $NAME --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"dynamodb:GetItem\",\"dynamodb:PutItem\",\"dynamodb:Scan\"],\"Resource\":\"arn:aws:dynamodb:$AWS_REGION:$ACCOUNT:table/$TABLE\"},
  {\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogStream\",\"logs:PutLogEvents\"],\"Resource\":\"arn:aws:logs:$AWS_REGION:$ACCOUNT:log-group:$LOG_GROUP:*\"}$SECRET_STATEMENT]}"

echo "== function"
MEMORY=2048   # also sets the CPU share: at 1024 MB loading the model libraries took over 30 s (LEARNINGS L23)
ENVIRONMENT="Variables={CLAIMSENSE_JUDGE=$MODEL,CLAIMSENSE_TIMEOUT=45,CLAIMSENSE_KEY_SECRET=$SECRET,LITELLM_LOCAL_MODEL_COST_MAP=True,CLAIMSENSE_COGNITO_POOL=$POOL,CLAIMSENSE_COGNITO_CLIENT=$CLIENT,CLAIMSENSE_DRAFTS_TABLE=$TABLE}"
if aws lambda get-function --function-name $NAME >/dev/null 2>&1; then
  aws lambda update-function-code --function-name $NAME --image-uri "$IMAGE" >/dev/null
  aws lambda wait function-updated --function-name $NAME
  aws lambda update-function-configuration --function-name $NAME --memory-size $MEMORY --environment "$ENVIRONMENT" >/dev/null
  aws lambda wait function-updated --function-name $NAME
else
  for attempt in 1 2 3 4 5 6; do   # a new role takes a few seconds to be usable
    aws lambda create-function --function-name $NAME --package-type Image --code ImageUri="$IMAGE" \
      --role "arn:aws:iam::$ACCOUNT:role/$ROLE" --architectures arm64 --memory-size $MEMORY --timeout 60 \
      --environment "$ENVIRONMENT" --tags project=$NAME >/dev/null && break
    [ $attempt = 6 ] && exit 1
    sleep 10
  done
  aws lambda wait function-active-v2 --function-name $NAME
fi

# The URL is public at the AWS level; the application refuses every request without a valid token.
aws lambda get-function-url-config --function-name $NAME >/dev/null 2>&1 ||
  aws lambda create-function-url-config --function-name $NAME --auth-type NONE >/dev/null
aws lambda add-permission --function-name $NAME --statement-id url --action lambda:InvokeFunctionUrl \
  --principal '*' --function-url-auth-type NONE >/dev/null 2>&1 || true
aws lambda add-permission --function-name $NAME --statement-id url-invoke --action lambda:InvokeFunction \
  --principal '*' --invoked-via-function-url >/dev/null 2>&1 || true

echo "== dashboard and alarm"
# The lab account may not allow CloudWatch writes; the service is deployed either way, so say so and go on.
aws cloudwatch put-dashboard --dashboard-name $NAME \
  --dashboard-body "$(python3 deploy/monitoring.py dashboard | sed "s/:ACCOUNT:/:$ACCOUNT:/")" >/dev/null ||
  echo "  WARNING: no dashboard (see the error above)"
aws cloudwatch put-metric-alarm --cli-input-json "$(python3 deploy/monitoring.py alarm)" ||
  echo "  WARNING: no alarm (see the error above)"

echo "deployed $TAG, model $MODEL: $(aws lambda get-function-url-config --function-name $NAME --query FunctionUrl --output text)"
