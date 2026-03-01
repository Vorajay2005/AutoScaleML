# ============================================================
# AutoScaleML — Production Dockerfile
# Multi-stage build for minimal image size
# Target: ~350MB (python:3.11-slim base)
# ============================================================

# ---- Build stage: install dependencies ----
FROM python:3.11-slim AS builder

WORKDIR /build

# System deps for sklearn / numpy compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps into /install for copying
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --prefix=/install --no-cache-dir -r requirements.txt


# ---- Runtime stage ----
FROM python:3.11-slim AS runtime

# Security: run as non-root
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY app/ app/

# Pre-train and cache model artifacts at build time
# (avoids cold-start training on first request)
RUN python -c "from app.model.sentiment_model import train_and_save; train_and_save()"

# Fix permissions
RUN chown -R appuser:appuser /app

USER appuser

# Expose inference port
EXPOSE 8000

# Health check for Docker/ECS
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Entrypoint: Gunicorn with Uvicorn workers for production
# Workers = 2 × vCPU + 1 (standard formula)
CMD ["sh", "-c", \
     "gunicorn app.main:app \
      --worker-class uvicorn.workers.UvicornWorker \
      --workers ${WORKERS:-4} \
      --bind 0.0.0.0:${PORT:-8000} \
      --timeout ${WORKER_TIMEOUT:-30} \
      --keep-alive 5 \
      --max-requests 10000 \
      --max-requests-jitter 1000 \
      --access-logfile - \
      --error-logfile - \
      --log-level ${LOG_LEVEL:-info}"]
