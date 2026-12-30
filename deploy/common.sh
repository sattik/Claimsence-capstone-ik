# Shared settings. The lab account only works in us-east-1.
export AWS_PROFILE="${AWS_PROFILE:-claimsense}" AWS_REGION=us-east-1 AWS_PAGER=""
NAME=claimsense
ROLE=claimsense-lambda
TABLE=claimsense-drafts
LOG_GROUP=/aws/lambda/claimsense
SECRET=claimsense/anthropic-key
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com"
pool_id() { aws cognito-idp list-user-pools --max-results 60 --query "UserPools[?Name=='$NAME'].Id | [0]" --output text; }
redact() { sed -E "s/$ACCOUNT/<account>/g"; }
