from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    llm_provider: Literal["ollama", "gemini", "groq"] = "ollama"
    ollama_model: str = "llama3.2:3b"
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_api_key: SecretStr | None = None
    groq_retrieval: Literal["postgres", "gemini"] = "postgres"
    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: SecretStr | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr | None = None

    @property
    def embedding_name(self) -> str | None:
        if self.llm_provider == "ollama":
            return "nomic-embed-text"
        if self.llm_provider == "groq" and self.groq_retrieval == "postgres":
            return None
        return "gemini-embedding-2"


class Settings(ModelSettings):
    database_url: str
    jwt_secret: SecretStr | None = None
