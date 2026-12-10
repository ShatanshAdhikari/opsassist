"""Composition root: long-lived services shared by the API and the worker."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from opsassist.config import Settings
from opsassist.credentials.crypto import KeyRing
from opsassist.credentials.store import CredentialStore
from opsassist.db import SessionFactory, create_engine, create_session_factory
from opsassist.identity.service import AuthService, SlidingWindowLimiter
from opsassist.integrations.calendar_provider import CALENDAR
from opsassist.integrations.github_client import InstallationTokens
from opsassist.integrations.github_provider import GitHubDeps
from opsassist.integrations.gmail_provider import GMAIL
from opsassist.integrations.google_deps import GoogleDeps
from opsassist.integrations.google_oauth import AccessTokens
from opsassist.knowledge.blobs import BlobStore, LocalBlobStore
from opsassist.llm.base import EmbeddingProvider, LLMProvider
from opsassist.llm.factory import (
    build_embedding_provider,
    build_llm_provider,
    build_planner_provider,
)
from opsassist.tools.factory import build_provider_factory
from opsassist.tools.gateway import ToolGateway


@dataclass
class Container:
    settings: Settings
    engine: AsyncEngine
    session_factory: SessionFactory
    auth: AuthService
    blobs: BlobStore
    embedder: EmbeddingProvider
    llm: LLMProvider | None
    question_limiter: SlidingWindowLimiter
    tools: ToolGateway
    credentials: CredentialStore
    github: GitHubDeps
    gmail: GoogleDeps
    calendar: GoogleDeps
    # Set only when PLANNER_MODEL differs from the answering model.
    planner_llm: LLMProvider | None = None

    @property
    def planning_llm(self) -> LLMProvider | None:
        """Without an answering model there are no model calls at all, planning included."""
        if self.llm is None:
            return None
        return self.planner_llm or self.llm

    def google_products(self) -> dict[str, GoogleDeps]:
        """Keyed by URL segment, which is also the attribute name."""
        return {"gmail": self.gmail, "calendar": self.calendar}

    async def close(self) -> None:
        await self.engine.dispose()


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings)
    factory = create_session_factory(engine)
    credentials = CredentialStore(
        KeyRing(settings.credential_keys, settings.credential_active_key_id)
    )
    github = GitHubDeps(settings, factory, credentials, InstallationTokens())
    gmail = GoogleDeps(settings, factory, credentials, GMAIL, AccessTokens(GMAIL.scope))
    calendar = GoogleDeps(settings, factory, credentials, CALENDAR, AccessTokens(CALENDAR.scope))
    return Container(
        settings=settings,
        engine=engine,
        session_factory=factory,
        auth=AuthService(settings, factory),
        blobs=LocalBlobStore(settings.blob_dir),
        embedder=build_embedding_provider(settings),
        llm=build_llm_provider(settings),
        question_limiter=SlidingWindowLimiter(settings.questions_per_minute, 60),
        tools=ToolGateway(
            settings, factory, build_provider_factory(settings, github, gmail, calendar)
        ),
        credentials=credentials,
        github=github,
        gmail=gmail,
        calendar=calendar,
        planner_llm=build_planner_provider(settings),
    )
