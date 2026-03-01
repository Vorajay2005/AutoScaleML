"""
Application configuration via environment variables.
All secrets/env-specific values come from the environment — never hardcoded.
"""
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False
    ENABLE_DOCS: bool = False  # Disable in prod; enable for dev
    WORKERS: int = 4
    ALLOWED_ORIGINS: List[str] = ["*"]

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    WORKER_TIMEOUT: int = 30

    # Redis
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""
    CACHE_TTL_SECONDS: int = 300  # 5 minutes

    # Rate limiting
    RATE_LIMIT_RPM: int = 1000  # Requests per minute per client IP

    # Model settings
    MODEL_PATH: str = "app/model/artifacts"
    DEFAULT_MODEL: str = "sentiment_v1"
    MAX_BATCH_SIZE: int = 64
    INFERENCE_TIMEOUT_SECONDS: float = 5.0

    # Circuit breaker
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 5
    CIRCUIT_BREAKER_RECOVERY_TIMEOUT: int = 30

    # Monitoring
    ENABLE_METRICS: bool = True
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"  # json | console

    # AWS / ECS
    AWS_REGION: str = "us-east-1"
    ECS_CLUSTER: str = ""
    SERVICE_NAME: str = "autoscaleml"


settings = Settings()
