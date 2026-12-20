#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TF_DIR="${ROOT_DIR}/infra/terraform"
STATE_FILE="${ROOT_DIR}/.local-data/terraform/terraform.tfstate"

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/env.sh"

echo "Destroying all Phase 7 AWS resources tracked in ${STATE_FILE}..."
terraform -chdir="${TF_DIR}" destroy -state="${STATE_FILE}" -auto-approve
echo "Teardown complete."
