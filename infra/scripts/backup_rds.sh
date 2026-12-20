#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TF_DIR="${ROOT_DIR}/infra/terraform"
STATE_FILE="${ROOT_DIR}/.local-data/terraform/terraform.tfstate"

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/env.sh"

RDS_ID="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw rds_identifier)"
BACKUPS_BUCKET="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw backups_s3_bucket)"
STAMP="$(date -u +%Y%m%d-%H%M%SZ)"
SNAP_ID="${RDS_ID}-manual-${STAMP}"

echo "Creating manual RDS snapshot: ${SNAP_ID}..."
SNAP_JSON="$(aws rds create-db-snapshot \
  --db-instance-identifier "${RDS_ID}" \
  --db-snapshot-identifier "${SNAP_ID}")"

echo "Waiting for snapshot ${SNAP_ID} to complete..."
aws rds wait db-snapshot-completed --db-snapshot-identifier "${SNAP_ID}"

echo "${SNAP_JSON}" | aws s3 cp - "s3://${BACKUPS_BUCKET}/rds-snapshots/${SNAP_ID}.json"
echo "Backup snapshot verified and metadata archived to s3://${BACKUPS_BUCKET}/rds-snapshots/${SNAP_ID}.json"
