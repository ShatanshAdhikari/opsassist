"""Validated application settings. All configuration enters through here."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["extractive", "ollama", "anthropic"]
EmbeddingProviderName = Literal["hash", "ollama"]

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


class McpStdioServer(BaseModel):
    """A local MCP server the deployment allows. The API can only refer to one by name."""

    command: str
    args: list[str] = []
    env: dict[str, str] = {}


class Settings(BaseSettings):
    # Commands run from the repository root or from backend/.
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: SecretStr
    db_pool_size: int = 10

    cookie_secure: bool = True
    cookie_name: str = "opsassist_session"
    session_idle_minutes: int = 120
    session_absolute_hours: int = 24
    allowed_origins: list[str] = []
    login_max_failures: int = 5
    login_window_seconds: int = 300
    questions_per_minute: int = 30

    blob_dir: Path = Path("./var/blobs")
    max_upload_bytes: int = 25 * 1024 * 1024
    max_pdf_pages: int = 2000
    max_extracted_chars: int = 5_000_000

    llm_provider: LLMProviderName = "extractive"
    llm_model: str = "llama3"
    llm_timeout_seconds: float = 180.0
    llm_max_output_tokens: int = 8000
    embedding_provider: EmbeddingProviderName = "hash"
    embedding_model: str = "nomic-embed-text"
    embedding_timeout_seconds: float = 60.0
    embedding_batch_size: int = 32
    ollama_url: str = "http://localhost:11434"
    # Layers to run on the GPU. 0 forces CPU. Unset lets Ollama decide.
    ollama_num_gpu: int | None = None
    # Context window in tokens. Ollama's own default is small and it truncates silently.
    ollama_num_ctx: int = 16_384
    # How long Ollama keeps a model loaded after a call, such as "30m". Unset uses Ollama's
    # default (5 minutes). Reloading a model costs seconds on the GPU and much more on the CPU.
    ollama_keep_alive: str | None = None
    # A separate, usually smaller, model that only chooses tools. Unset uses LLM_MODEL for both
    # steps. Same provider as LLM_PROVIDER, so it adds no new place data is sent.
    planner_model: str | None = None
    # GPU layers for the planner model only. Unset lets Ollama decide; OLLAMA_NUM_GPU is not used.
    planner_ollama_num_gpu: int | None = None
    anthropic_api_key: SecretStr | None = None
    external_model_data_approved: bool = False

    retrieval_candidates: int = 40
    retrieval_top_k: int = 8
    retrieval_max_per_document: int = 4
    retrieval_max_context_chars: int = 16_000
    retrieval_min_dense_similarity: float = 0.62
    retrieval_min_term_coverage: float = 0.6
    max_question_chars: int = 4000
    stale_after_days: int = 365

    # Limits for one question, across planning, tool calls and the answer (ADR-0013).
    assistant_max_seconds: float = 300.0
    assistant_max_tokens_per_question: int = 24_000
    assistant_history_turns: int = 3
    planner_timeout_seconds: float = 120.0
    planner_max_tool_calls: int = 4
    planner_max_output_tokens: int = 1000
    planner_max_catalog_chars: int = 12_000
    assistant_max_tool_context_chars: int = 16_000

    worker_poll_seconds: float = 1.0
    worker_lease_seconds: int = 120
    job_max_attempts: int = 5
    job_backoff_base_seconds: float = 5.0

    tool_default_timeout_seconds: float = 20.0
    tool_max_timeout_seconds: float = 60.0
    tool_read_retries: int = 2
    tool_retry_base_seconds: float = 0.5
    tool_calls_per_minute: int = 60
    tool_breaker_failures: int = 5
    tool_breaker_cooldown_seconds: float = 30.0
    tool_max_argument_bytes: int = 64 * 1024
    tool_max_output_chars: int = 200_000
    tool_max_schema_bytes: int = 64 * 1024
    tool_max_discovered: int = 200
    # Hosts allowed despite resolving privately, and over plain HTTP. For internal MCP servers
    # and local development. Empty means public HTTPS only.
    tool_allowed_private_hosts: list[str] = []
    mcp_stdio_servers: dict[str, McpStdioServer] = {}

    # Base64 keys encrypting stored credentials, by id. Keep an old key until
    # `opsassist rotate-credential-keys` has moved everything to the active one.
    credential_keys: dict[str, SecretStr] = {}
    credential_active_key_id: str | None = None
    github_api_url: str = "https://api.github.com"
    github_max_response_bytes: int = 10 * 1024 * 1024

    # Gmail and Calendar, read-only, one OAuth client. docs/GMAIL_SETUP.md explains how to get it.
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: SecretStr | None = None
    google_oauth_redirect_uri: str = "http://localhost:5173/api/v1/oauth/google/callback"
    google_oauth_authorize_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_oauth_token_url: str = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL
    google_oauth_revoke_url: str = "https://oauth2.googleapis.com/revoke"
    gmail_api_url: str = "https://gmail.googleapis.com"
    gmail_max_response_bytes: int = 25 * 1024 * 1024
    # Mail is more private than other sources, so sending it to an external model is its own
    # decision, on top of EXTERNAL_MODEL_DATA_APPROVED.
    external_model_mail_approved: bool = False
    calendar_api_url: str = "https://www.googleapis.com"
    calendar_max_response_bytes: int = 5 * 1024 * 1024
    # Who meets whom and when is as private as mail, so it has its own decision too.
    external_model_calendar_approved: bool = False

    @model_validator(mode="after")
    def _check_production_safety(self) -> Settings:
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        if self.uses_external_model and not self.external_model_data_approved:
            raise ValueError(
                "A configured model provider sends data off this machine. Set "
                "EXTERNAL_MODEL_DATA_APPROVED=true only after an explicit data-processing "
                "decision (docs/SECURITY_MODEL.md section 6)."
            )
        return self

    @property
    def uses_external_model(self) -> bool:
        if self.llm_provider == "anthropic":
            return True
        uses_ollama = self.llm_provider == "ollama" or self.embedding_provider == "ollama"
        host = urlparse(self.ollama_url).hostname or ""
        # Inside compose the host daemon is reached by name but stays on this machine.
        return uses_ollama and host not in LOOPBACK_HOSTS | {"host.docker.internal"}


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
