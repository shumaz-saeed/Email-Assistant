from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    google_client_id: str = ""
    google_client_secret: str = ""

    # LLM — Google AI Studio / OpenRouter / OpenAI
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    openai_api_key: str = ""          # kept for compatibility; falls back to openrouter key
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.1-flash-lite"

    # Database
    database_url: str = "sqlite+aiosqlite:///./app.db"
    app_secret_key: str = "change-me-in-production"
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    chroma_persist_dir: str = "./chroma_data"

    google_redirect_uri: str = "http://localhost:8000/api/auth/callback"
    google_scopes: list[str] = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/calendar",
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
    ]

    # ── Derived helpers (not .env vars) ──────────────────────────────────────

    @property
    def effective_api_key(self) -> str:
        """Return the best available API key."""
        if self.llm_provider == "gemini":
            return self.gemini_api_key or self.openai_api_key
        if self.llm_provider == "openrouter":
            return self.openrouter_api_key or self.openai_api_key
        return self.openai_api_key or self.openrouter_api_key

    @property
    def effective_base_url(self) -> str | None:
        """Return the LLM base URL (None = use OpenAI default)."""
        if self.llm_provider == "gemini":
            return "https://generativelanguage.googleapis.com/v1beta/openai/"
        if self.llm_provider == "openrouter":
            return "https://openrouter.ai/api/v1"
        return None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
