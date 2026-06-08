import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Demo mode
    MOCK_MODE: bool = False

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # PostgreSQL
    DB_HOST: str = "db"
    DB_PORT: int = 5432
    DB_NAME: str = "mediquery"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"

    # Auth
    JWT_SECRET: str
    JWT_EXPIRES_IN: str = "24h"

    # Server
    PORT: int = 5000
    NODE_ENV: str = "development"
    CORS_ORIGIN: str = "http://localhost:3000"

    # File uploads
    UPLOAD_DIR: str = "/app/uploads"
    MAX_FILE_SIZE_MB: int = 20

    # RAG config
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    RETRIEVAL_K: int = 6
    MMR_LAMBDA: float = 0.5

    # Celery / Redis
    REDIS_URL: str = "redis://redis:6379/0"

    class Config:
        # Allow env var names to match exactly; BaseSettings already does this.
        env_file = None


def get_settings() -> Settings:
    # Fail fast with clear error if required env vars are missing.
    required = ["JWT_SECRET"]
    if not os.getenv("MOCK_MODE", "").lower() in ("1", "true", "yes", "on"):
        required.append("OPENAI_API_KEY")
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")
    return Settings()

