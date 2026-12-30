#!/usr/bin/env bash
# Put an earlier image back on the function. Images are tagged with the commit they were built from.
#   ./deploy/rollback.sh            list the images that can be restored, newest first
#   ./deploy/rollback.sh <commit>   roll back to that one
# Only the code changes: model setting, timeout, memory and key stay as they are.
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/common.sh
CURRENT=$(aws lambda get-function --function-name $NAME --query Code.ImageUri --output text | sed 's/.*://')
if [ $# -ne 1 ]; then
  echo "running now: $CURRENT"
  aws ecr describe-images --repository-name $NAME \
    --query 'reverse(sort_by(imageDetails[?imageTags], &imagePushedAt))[].[imageTags[0], imagePushedAt]' --output text
  exit 0
fi
aws ecr describe-images --repository-name $NAME --image-ids imageTag="$1" >/dev/null
aws lambda update-function-code --function-name $NAME --image-uri "$REGISTRY/$NAME:$1" >/dev/null
aws lambda wait function-updated --function-name $NAME
echo "rolled back from $CURRENT to $1 at $(date -u +%H:%M:%SZ). Now verify: draft a claim and check the dashboard."
