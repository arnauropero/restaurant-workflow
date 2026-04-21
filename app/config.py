from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Anthropic
    anthropic_api_key: str
    claude_model: str = "claude-sonnet-4-6"
    max_tool_iterations: int = 10

    # Twilio
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_whatsapp_number: str

    # Database
    database_url: str

    # Redis (for idempotency + rate limiting)
    redis_url: str = "redis://localhost:6379/0"

    # App
    app_env: str = "development"
    debug: bool = False

    # Conversation
    max_history_turns: int = 20          # turns kept per conversation
    summary_threshold_turns: int = 15    # trigger summarization at this point

    # SaaS
    default_plan: str = "free"           # free | pro | enterprise


@lru_cache
def get_settings() -> Settings:
    return Settings()
