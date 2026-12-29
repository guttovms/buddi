from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    public_url: str
    port: int = 8000
    llm_provider: Literal["plan", "api"] = "plan"
    llm_model: Literal["sonnet", "haiku"] = "sonnet"
    anthropic_api_key: SecretStr | None = None
    drafts_per_account: int = 50
    drafts_in_all: int = 500
    speech_model: Literal["small", "large-v3-turbo"] = "large-v3-turbo"
