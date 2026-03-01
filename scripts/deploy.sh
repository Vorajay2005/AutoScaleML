#!/usr/bin/env bash
# ============================================================
# AutoScaleML — Manual AWS Deployment Script
# Usage: ./scripts/deploy.sh [environment] [image_tag]
# ============================================================
set -euo pipefail

ENVIRONMENT="${1:-production}"
IMAGE_TAG="${2:-$(git rev-parse --short HEAD)}"
AWS_REGION="${AWS_REGION:-us-east-1}"
APP_NAME="autoscaleml"
PREFIX="${APP_NAME}-${ENVIRONMENT}"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }
error() { log "ERROR: $*" >&2; exit 1; }

# ── Validate prerequisites ───────────────────────────────
command -v aws   >/dev/null || error "AWS CLI not found. Install: https://aws.amazon.com/cli/"
command -v docker>/dev/null || error "Docker not found."
aws sts get-caller-identity >/dev/null || error "AWS credentials not configured."

# ── Get ECR URI ───────────────────────────────────────────
log "Fetching ECR repository URI..."
ECR_URI=$(aws ecr describe-repositories \
    --repository-names "${APP_NAME}" \
    --region "${AWS_REGION}" \
    --query "repositories[0].repositoryUri" \
    --output text 2>/dev/null) || error "ECR repository '${APP_NAME}' not found. Run 'terraform apply' first."

FULL_IMAGE="${ECR_URI}:${IMAGE_TAG}"
log "Target image: ${FULL_IMAGE}"

# ── Build Docker image ────────────────────────────────────
log "Building Docker image..."
docker build \
    -f docker/Dockerfile \
    -t "${FULL_IMAGE}" \
    -t "${ECR_URI}:latest" \
    --platform linux/amd64 \
    .
log "Build complete."

# ── Push to ECR ───────────────────────────────────────────
log "Logging in to ECR..."
aws ecr get-login-password --region "${AWS_REGION}" | \
    docker login --username AWS --password-stdin "${ECR_URI%%/*}"

log "Pushing image to ECR..."
docker push "${FULL_IMAGE}"
docker push "${ECR_URI}:latest"
log "Push complete."

# ── Update ECS service ────────────────────────────────────
CLUSTER="${PREFIX}-cluster"
SERVICE="${PREFIX}-service"

log "Forcing ECS service deployment (cluster: ${CLUSTER}, service: ${SERVICE})..."
aws ecs update-service \
    --cluster "${CLUSTER}" \
    --service "${SERVICE}" \
    --force-new-deployment \
    --region "${AWS_REGION}" \
    --output text --query "service.serviceName" >/dev/null

# ── Wait for stability ────────────────────────────────────
log "Waiting for service to stabilize (may take 3-5 minutes)..."
aws ecs wait services-stable \
    --cluster "${CLUSTER}" \
    --services "${SERVICE}" \
    --region "${AWS_REGION}"

log "Deployment complete! Image: ${FULL_IMAGE}"

# ── Print endpoint ────────────────────────────────────────
ALB_DNS=$(aws elbv2 describe-load-balancers \
    --names "${PREFIX}-alb" \
    --region "${AWS_REGION}" \
    --query "LoadBalancers[0].DNSName" \
    --output text 2>/dev/null || echo "unknown")
log "API endpoint: http://${ALB_DNS}/v1/predict"
