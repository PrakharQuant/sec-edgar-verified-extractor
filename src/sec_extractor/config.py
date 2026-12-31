"""Pydantic Settings management for configuration."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SEC Compliance
    sec_user_agent: str = Field(
        default="Prakhar Gupta (bestofprakhar@gmail.com) - Research Pipeline",
        description="Required SEC EDGAR User-Agent with contact info",
    )
    max_requests_per_second: float = Field(default=8.0, ge=1.0, le=10.0)

    # LLM
    llm_provider: Literal["openai", "gemini"] = "openai"
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    llm_model: str | None = None  # Override default model if set

    # Paths
    cache_dir: Path = Field(default=Path("./data/cache"))
    output_dir: Path = Field(default=Path("./data/output"))

    # Extraction
    max_retries: int = Field(default=2, ge=0, le=5)
    fuzzy_threshold: float = Field(default=95.0, ge=80.0, le=100.0)
    xbrl_tolerance_pct: float = Field(default=5.0, ge=0.0)

    def get_llm_model(self) -> str:
        """Return the appropriate model name based on provider."""
        if self.llm_model:
            return self.llm_model
        return "gpt-4o" if self.llm_provider == "openai" else "gemini-1.5-pro"


settings = Settings()
