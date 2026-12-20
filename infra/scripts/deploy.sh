#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TF_DIR="${ROOT_DIR}/infra/terraform"
STATE_DIR="${ROOT_DIR}/.local-data/terraform"
STATE_FILE="${STATE_DIR}/terraform.tfstate"

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/env.sh"

mkdir -p "${STATE_DIR}"

AWS_REGION="${AWS_DEFAULT_REGION:-ap-south-1}"
IMAGE_TAG="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"

echo "==> [1/6] Checking AWS caller identity & Docker daemon..."
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
docker info >/dev/null 2>&1 || {
  echo "ERROR: Docker daemon is not running. Start Docker Desktop first." >&2
  exit 1
}

echo "==> [2/6] Initializing Terraform (state -> ${STATE_FILE})..."
terraform -chdir="${TF_DIR}" init -input=false

echo "==> [3/6] Bootstrapping ECR repository..."
terraform -chdir="${TF_DIR}" apply \
  -state="${STATE_FILE}" \
  -input=false \
  -auto-approve \
  -target=aws_ecr_repository.api \
  -target=aws_ecr_lifecycle_policy.api

ECR_URL="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw ecr_repository_url)"

echo "==> [4/6] Building & pushing backend container (${ECR_URL}:${IMAGE_TAG})..."
aws ecr get-login-password --region "${AWS_REGION}" | \
  docker login --username AWS --password-stdin "${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

docker build --platform linux/arm64 \
  -t "${ECR_URL}:${IMAGE_TAG}" \
  -t "${ECR_URL}:latest" \
  "${ROOT_DIR}/backend"

docker push "${ECR_URL}:${IMAGE_TAG}"
docker push "${ECR_URL}:latest"

echo "==> [5/6] Provisioning full AWS stack via Terraform..."
terraform -chdir="${TF_DIR}" apply \
  -state="${STATE_FILE}" \
  -input=false \
  -auto-approve \
  -var="container_image_tag=${IMAGE_TAG}"

APP_URL="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw app_url)"
CF_DIST_ID="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw cloudfront_distribution_id)"
S3_BUCKET="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw frontend_s3_bucket)"
ECS_CLUSTER="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw ecs_cluster_name)"
ECS_SERVICE="$(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw ecs_service_name)"

echo "==> [6/6] Building & deploying React frontend + waiting for ECS stability..."
npm --prefix "${ROOT_DIR}/frontend" run build
aws s3 sync "${ROOT_DIR}/frontend/dist" "s3://${S3_BUCKET}" --delete \
  --cache-control "public,max-age=31536000,immutable" \
  --exclude "index.html"
aws s3 cp "${ROOT_DIR}/frontend/dist/index.html" "s3://${S3_BUCKET}/index.html" \
  --cache-control "no-cache,no-store,must-revalidate"

aws cloudfront create-invalidation --distribution-id "${CF_DIST_ID}" --paths "/*" >/dev/null
aws ecs update-service --cluster "${ECS_CLUSTER}" --service "${ECS_SERVICE}" --force-new-deployment >/dev/null
aws ecs wait services-stable --cluster "${ECS_CLUSTER}" --services "${ECS_SERVICE}"

echo "==> Verifying live health endpoint: ${APP_URL}/api/v1/health"
for attempt in $(seq 1 12); do
  if curl -fsS "${APP_URL}/api/v1/health"; then
    echo ""
    echo "Deployment complete!"
    echo "Public URL: ${APP_URL}"
    echo "Dashboard:  $(terraform -chdir="${TF_DIR}" output -state="${STATE_FILE}" -raw cloudwatch_dashboard_url)"
    echo "Reminder: Confirm the SNS subscription email sent to your alert inbox."
    exit 0
  fi
  echo "Waiting for CloudFront + ALB propagation (attempt ${attempt}/12)..."
  sleep 10
done

echo "WARNING: Stack deployed, but CloudFront health probe timed out; check ${APP_URL}/api/v1/health shortly." >&2
