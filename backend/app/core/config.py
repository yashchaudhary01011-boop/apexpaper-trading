from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "ApexPaper Trading Simulator"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    SECRET_KEY: str = "dev-only-change-me-in-production-use-64-char-random-string"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = "sqlite+aiosqlite:///./paper_trading.db"
    REDIS_URL: str = ""

    PRIMARY_CRYPTO_PROVIDER: str = "binance"
    MARKET_STALE_THRESHOLD_MS: int = 15000
    ENABLE_SIMULATED_FALLBACK: bool = True

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    FOUNDER_EMAIL: str = ""
    FOUNDER_USERNAME: str = "founder"
    FOUNDER_PASSWORD: str = ""

    # Optional LLM configuration for ApexPilot AI Strategy Architect (never hardcoded)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    AI_TIMEOUT_SECONDS: float = 15.0
    AI_MAX_TOKENS: int = 1200

    # Isolated Python Code Lab Sandbox Runner (recommended in production)
    SANDBOX_RUNNER_URL: str = ""
    SANDBOX_RUNNER_SECRET: str = ""
    ALLOW_LOCAL_INPROCESS_SANDBOX: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    env = s.ENVIRONMENT.lower().strip()
    if env not in {"development", "dev", "local", "test"}:
        if (
            not s.SECRET_KEY
            or len(s.SECRET_KEY) < 32
            or s.SECRET_KEY.startswith("dev-only-")
            or s.SECRET_KEY.startswith("change-me")
        ):
            raise RuntimeError("SECRET_KEY must be a strong (>=32 char) random value outside local/test environments.")
    return s
