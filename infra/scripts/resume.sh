#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TF_DIR="${ROOT_DIR}/infra/terraform"
STATE_FILE="${ROOT_DIR}/.local-data/terraform/terraform.tfstate"

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/env.sh"

ECS_CLUSTER="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw ecs_cluster_name)"
ECS_SERVICE="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw ecs_service_name)"
RDS_ID="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw rds_identifier)"
APP_URL="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw app_url)"

RDS_STATUS="$(aws rds describe-db-instances --db-instance-identifier "${RDS_ID}" --query "DBInstances[0].DBInstanceStatus" --output text)"
if [[ "${RDS_STATUS}" == "stopped" ]]; then
  echo "Starting RDS instance ${RDS_ID}..."
  aws rds start-db-instance --db-instance-identifier "${RDS_ID}" >/dev/null
fi
echo "Waiting for RDS instance ${RDS_ID} to become available..."
aws rds wait db-instance-available --db-instance-identifier "${RDS_ID}"

echo "Scaling ECS service ${ECS_SERVICE} to 1..."
aws ecs update-service --cluster "${ECS_CLUSTER}" --service "${ECS_SERVICE}" --desired-count 1 >/dev/null
aws ecs wait services-stable --cluster "${ECS_CLUSTER}" --services "${ECS_SERVICE}"

echo "Resumed! Checking ${APP_URL}/api/v1/health"
curl -fsS "${APP_URL}/api/v1/health"
echo ""
