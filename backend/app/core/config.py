"""Application configuration.

Secrets are read from environment variables / backend/app/.env only. They are never
serialised to the frontend; the settings API exposes boolean flags instead.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / "app" / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ app
    app_name: str = "GrowthBrain"
    app_version: str = "1.0.0"
    environment: Literal["local", "development", "production", "test"] = "local"
    debug: bool = False
    api_prefix: str = "/api"
    # Demo builds run without login. Set API_KEY to require X-API-Key on all
    # mutating routes (optional security layer, disabled by default).
    api_key: str | None = None
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    demo_user_email: str = "demo@growthbrain.local"
    demo_user_name: str = "GrowthBrain Demo"

    # ------------------------------------------------------------- database
    database_url: str = "sqlite+aiosqlite:///./data/growthbrain.db"
    checkpoint_backend: Literal["sqlite", "memory", "postgres"] = "sqlite"
    checkpoint_db_path: str = "./data/checkpoints.db"
    checkpoint_database_url: str | None = None
    db_echo: bool = False

    # ------------------------------------------------------------------ LLM
    llm_provider: Literal["nvidia", "ollama", "mock"] = "nvidia"
    llm_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    llm_base_url: str | None = None
    llm_temperature: float = 0.4
    llm_max_tokens: int = 3072
    llm_timeout_seconds: int = 120
    llm_max_retries: int = 2

    nvidia_api_key: str | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.1:8b"

    # --------------------------------------------------------------- search
    search_provider: Literal["mock", "searxng", "tavily", "firecrawl"] = "tavily"
    searxng_base_url: str = "http://localhost:8080"
    tavily_api_key: str | None = None
    firecrawl_api_key: str | None = None
    firecrawl_api_url: str = "https://api.firecrawl.dev"
    search_timeout_seconds: int = 20

    # ------------------------------------------------------------ research
    github_token: str | None = None
    github_api_base_url: str = "https://api.github.com"
    github_timeout_seconds: int = 25
    rss_feeds: str = (
        "https://techcrunch.com/feed/,"
        "https://news.ycombinator.com/rss,"
        "https://www.theverge.com/rss/index.xml"
    )
    fetch_timeout_seconds: int = 20
    fetch_max_bytes: int = 3_000_000
    # trafilatura extracts article text locally; firecrawl is used as a fallback
    # for JS-heavy pages when a key is configured.
    page_extractor: Literal["trafilatura", "beautifulsoup"] = "trafilatura"
    research_cache_ttl_hours: int = 168
    research_depth_default: int = 2
    max_research_iterations: int = 4
    max_research_tasks: int = 14
    max_marketing_iterations: int = 4
    max_marketing_tasks: int = 12
    max_content_revisions: int = 2

    # ---------------------------------------------------------- publishing
    # Publishing is always live. There is no mock publisher: every external post
    # goes through a real platform adapter after the approval gate passes.
    linkedin_access_token: str | None = None
    linkedin_author_urn: str | None = None
    instagram_access_token: str | None = None
    instagram_account_id: str | None = None
    # Canonical Graph base. Some deployments put a token in META_GRAPH_API;
    # that value is treated as a token alias below, never as a URL.
    facebook_graph_base_url: str = "https://graph.facebook.com/v21.0"
    meta_graph_api: str = "https://graph.facebook.com/v21.0"
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    facebook_page_id: str | None = None
    facebook_page_access_token: str | None = None
    # Accepted aliases so existing Meta env naming also works.
    meta_page_id: str | None = None
    meta_page_access_token: str | None = None
    facebook_access_token: str | None = None
    publish_timeout_seconds: int = 30

    # ------------------------------------------------------------ approval
    approval_ttl_minutes: int = 60
    approval_sweep_seconds: int = 30

    # -------------------------------------------------------------- memory
    memory_retention_days: int = 365
    memory_top_k: int = 6
    chroma_enabled: bool = False
    chroma_path: str = "./data/chroma"

    # ---------------------------------------------------------------- misc
    mock_external_apis: bool = False
    artifact_dir: str = "./data/artifacts"
    log_level: str = "INFO"
    serve_frontend: bool = False

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return ",".join(part.strip() for part in value.split(",") if part.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin for origin in self.cors_origins.split(",") if origin]

    @property
    def rss_feed_list(self) -> list[str]:
        return [feed.strip() for feed in self.rss_feeds.split(",") if feed.strip()]

    @property
    def publishing_mode(self) -> str:
        """Kept for read-only API consumers. Publishing is always live."""
        return "live"

    @property
    def resolved_meta_graph_base(self) -> str:
        value = (self.meta_graph_api or "").strip()
        if value.startswith(("http://", "https://")):
            return value.rstrip("/")
        return self.facebook_graph_base_url.rstrip("/")

    @property
    def resolved_facebook_page_id(self) -> str | None:
        return self.facebook_page_id or self.meta_page_id

    @property
    def resolved_facebook_page_token(self) -> str | None:
        token_alias = (
            self.meta_graph_api
            if not (self.meta_graph_api or "").startswith(("http://", "https://"))
            else None
        )
        return (
            self.facebook_page_access_token
            or self.meta_page_access_token
            or self.facebook_access_token
            or token_alias
        )

    @property
    def resolved_llm_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url.rstrip("/")
        if self.llm_provider == "nvidia":
            return self.nvidia_base_url.rstrip("/")
        if self.llm_provider == "ollama":
            return self.ollama_base_url.rstrip("/")
        return ""

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_provider == "nvidia" and self.llm_model == Settings.model_fields["llm_model"].default:
            return self.nvidia_model
        if self.llm_provider == "ollama" and self.llm_model == Settings.model_fields["llm_model"].default:
            return self.ollama_model
        return self.llm_model

    def provider_key_configured(self, provider: str | None = None) -> bool:
        provider = provider or self.llm_provider
        if provider == "nvidia":
            return bool(self.nvidia_api_key)
        if provider == "ollama":
            return True  # local, no key required
        if provider == "mock":
            return True
        return False

    @property
    def data_dir(self) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DATA_DIR

    @property
    def artifacts_path(self) -> Path:
        path = Path(self.artifact_dir)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
