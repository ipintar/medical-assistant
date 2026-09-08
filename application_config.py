"""Enhanced application configuration with pydantic-settings support."""
import os
from pydantic_settings import BaseSettings
from typing import Literal


class ApplicationProperties(BaseSettings):
    """Centralized runtime configuration loaded from environment variables."""

    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    rxnav_base_url: str = "https://rxnav.nlm.nih.gov/REST"
    openfda_base_url: str = "https://api.fda.gov"
    callback_timeout_seconds: int = 30
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    database_url: str = os.getenv("DATABASE_URL", "postgresql+asyncpg://user:password@localhost/medical_assistant")


# Global instance loaded from environment variables at startup
app_properties = ApplicationProperties()
