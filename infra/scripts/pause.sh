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

echo "Scaling ECS service ${ECS_SERVICE} to 0..."
aws ecs update-service --cluster "${ECS_CLUSTER}" --service "${ECS_SERVICE}" --desired-count 0 >/dev/null
aws ecs wait services-stable --cluster "${ECS_CLUSTER}" --services "${ECS_SERVICE}"

echo "Stopping RDS instance ${RDS_ID} (stays stopped up to 7 days)..."
aws rds stop-db-instance --db-instance-identifier "${RDS_ID}" >/dev/null || true

echo "Paused compute and RDS instance. S3/CloudFront/backups remain intact."
