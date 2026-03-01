#!/usr/bin/env bash
# ============================================================
# AutoScaleML — Local Development Quick Start
# ============================================================
set -euo pipefail

log() { echo "[$(date -u +%T)] $*"; }

case "${1:-start}" in
  start)
    log "Starting AutoScaleML stack (3 API replicas)..."
    docker-compose -f docker/docker-compose.yml up --build --scale api=3 -d
    log "Stack started. Services:"
    log "  API (via Nginx) : http://localhost:80/v1/predict"
    log "  API (direct)    : http://localhost:8000/v1/predict (first replica)"
    log "  Prometheus      : http://localhost:9090"
    log "  Grafana         : http://localhost:3000 (admin/admin)"
    log "  Docs            : http://localhost:80/docs"
    ;;

  stop)
    log "Stopping AutoScaleML stack..."
    docker-compose -f docker/docker-compose.yml down
    ;;

  logs)
    docker-compose -f docker/docker-compose.yml logs -f api
    ;;

  scale)
    REPLICAS="${2:-3}"
    log "Scaling API to ${REPLICAS} replicas..."
    docker-compose -f docker/docker-compose.yml up --scale api="${REPLICAS}" -d --no-recreate
    ;;

  test)
    log "Running tests..."
    REDIS_HOST=localhost pytest -v
    ;;

  load-test)
    log "Running quick load test (500 concurrent, 5000 total)..."
    python load_testing/stress_test.py \
        --url http://localhost:80 \
        --concurrency 500 \
        --total 5000
    ;;

  *)
    echo "Usage: $0 {start|stop|logs|scale N|test|load-test}"
    exit 1
    ;;
esac
