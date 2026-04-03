"""
Configuration Management for XinyiAgent

Loads configuration from environment variables with type validation.
Uses pydantic-settings for robust configuration management.
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    Environment variables are prefixed with XINYI_ to avoid conflicts.
    """
    
    model_config = SettingsConfigDict(
        env_prefix="XINYI_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # ===== Core Settings =====
    log_level: str = "INFO"
    env: str = "development"
    
    # ===== Server Settings =====
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    
    # ===== BFF Layer Settings =====
    bff_secret_key: str = "your-secret-key-change-in-production"
    bff_algorithm: str = "HS256"
    bff_access_token_expire_minutes: int = 30
    bff_rate_limit_per_minute: int = 100
    
    # ===== Redis Settings =====
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: Optional[str] = None
    
    # ===== Database Settings =====
    database_url: str = "sqlite+aiosqlite:///./xinyi_agent.db"
    
    # ===== Worker Layer (LangGraph) Settings =====
    worker_max_iterations: int = 50
    worker_timeout_seconds: int = 300
    worker_checkpoint_interval: int = 5
    
    # ===== Tool Server Settings =====
    tool_server_url: str = "http://localhost:8001"
    tool_timeout_seconds: int = 60
    tool_max_retries: int = 3
    
    # ===== LLM Configuration =====
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.7
    llm_max_tokens: int = 4096
    openai_api_key: Optional[str] = None
    
    # ===== Monitoring & Tracing =====
    enable_tracing: bool = True
    tracing_endpoint: str = "http://localhost:4317"
    prometheus_port: int = 9090
    
    # ===== Human-in-the-loop =====
    human_approval_required: bool = False
    human_approval_timeout_seconds: int = 600
    
    @property
    def redis_url(self) -> str:
        """Build Redis connection URL."""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"
    
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.env == "production"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.env == "development"


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Uses lru_cache to ensure settings are loaded only once.
    """
    return Settings()


# Global settings instance
settings = get_settings()
