"""Build providers from settings. Settings validation enforces the egress approval."""

from __future__ import annotations

from opsassist.config import Settings
from opsassist.llm.anthropic_provider import AnthropicLLMProvider
from opsassist.llm.base import EmbeddingProvider, LLMProvider
from opsassist.llm.hashing import HashEmbeddingProvider
from opsassist.llm.ollama import OllamaEmbeddingProvider, OllamaLLMProvider


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "ollama":
        return OllamaEmbeddingProvider(
            settings.ollama_url,
            settings.embedding_model,
            settings.embedding_timeout_seconds,
            settings.embedding_batch_size,
        )
    return HashEmbeddingProvider()


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    """Return None for `extractive` mode, which answers with excerpts and no model."""
    return _build(settings, settings.llm_model, settings.ollama_num_gpu)


def build_planner_provider(settings: Settings) -> LLMProvider | None:
    """The model that chooses tools. None means the answering model plans too."""
    if settings.planner_model is None:
        return None
    return _build(settings, settings.planner_model, settings.planner_ollama_num_gpu)


def _build(settings: Settings, model: str, num_gpu: int | None) -> LLMProvider | None:
    if settings.llm_provider == "ollama":
        return OllamaLLMProvider(
            settings.ollama_url,
            model,
            settings.llm_timeout_seconds,
            num_gpu,
            settings.ollama_num_ctx,
            settings.ollama_keep_alive,
        )
    if settings.llm_provider == "anthropic":
        api_key = settings.anthropic_api_key
        return AnthropicLLMProvider(
            model,
            api_key.get_secret_value() if api_key else None,
            settings.llm_timeout_seconds,
        )
    return None
