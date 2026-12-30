#!/usr/bin/env bash
# Delete everything deploy.sh creates, and the model key secret so no key is left behind. Nothing else:
# each command names a claimsense resource.
set -uo pipefail
cd "$(dirname "$0")/.."
source deploy/common.sh
gone() { echo "$1"; shift; "$@" >/dev/null 2>&1 || echo "  (not found or not deleted)"; }
gone "function url" aws lambda delete-function-url-config --function-name $NAME
gone "function" aws lambda delete-function --function-name $NAME
gone "role policy" aws iam delete-role-policy --role-name $ROLE --policy-name $NAME
gone "role" aws iam delete-role --role-name $ROLE
POOL=$(pool_id)
[ "$POOL" != "None" ] && gone "user pool" aws cognito-idp delete-user-pool --user-pool-id "$POOL"
gone "table" aws dynamodb delete-table --table-name $TABLE
gone "model key secret" aws secretsmanager delete-secret --secret-id $SECRET --force-delete-without-recovery
gone "alarm" aws cloudwatch delete-alarms --alarm-names $NAME-failures
gone "dashboard" aws cloudwatch delete-dashboards --dashboard-names $NAME
gone "log group" aws logs delete-log-group --log-group-name $LOG_GROUP
gone "image repository" aws ecr delete-repository --repository-name $NAME --force
