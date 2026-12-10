"""What differs between Google products, and the plumbing each one's tools share.

Gmail and Calendar are separate connections with separate grants (ADR-0015). A `GoogleProduct`
holds everything that differs, so sign-in, disconnect and token handling are written once.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import httpx

from opsassist.config import Settings
from opsassist.credentials.crypto import CredentialDecryptError
from opsassist.credentials.store import CredentialStore
from opsassist.db import SessionFactory, tenant_scope
from opsassist.integrations.google_oauth import (
    AccessTokens,
    GoogleApi,
    GoogleConnection,
    new_http_client,
)
from opsassist.models import IntegrationConnection
from opsassist.tools.base import (
    CredentialRejected,
    ProviderTimeout,
    ServerKind,
    ToolDescriptor,
    ToolProvider,
)


class GoogleToolProvider(ToolProvider, Protocol):
    async def verify(self, *, timeout_seconds: float) -> None:
        """Prove the sign-in still works, with one read."""
        ...


@dataclass(frozen=True)
class GoogleProduct:
    provider: str  # IntegrationConnection.provider
    label: str  # Shown to people, as in "Gmail (me@example.com)".
    kind: ServerKind
    slug: str  # Tool server slug, so tool IDs read like "gmail.threads_search".
    scope: str  # The one scope requested and accepted.
    api_url: Callable[[Settings], str]
    max_response_bytes: Callable[[Settings], int]
    # A read that proves the sign-in works and names the account, from the product's own API.
    identity_path: str
    identity_field: str
    tools: Mapping[str, ToolDescriptor]
    make_provider: Callable[[GoogleDeps, uuid.UUID, uuid.UUID], GoogleToolProvider]


@dataclass(frozen=True)
class GoogleDeps:
    settings: Settings
    session_factory: SessionFactory
    credentials: CredentialStore
    product: GoogleProduct
    tokens: AccessTokens
    transport: httpx.AsyncBaseTransport | None = None


def new_api(deps: GoogleDeps, http: httpx.AsyncClient, connection: GoogleConnection) -> GoogleApi:
    settings = deps.settings
    return GoogleApi(
        http,
        settings,
        deps.tokens,
        connection,
        base_url=deps.product.api_url(settings),
        max_response_bytes=deps.product.max_response_bytes(settings),
    )


async def identify(api: GoogleApi, product: GoogleProduct) -> str:
    """The account's address, or empty when the product's answer does not name one."""
    body = await api.get(product.identity_path)
    value = body.get(product.identity_field) if isinstance(body, dict) else None
    return value if isinstance(value, str) else ""


async def load_connection(
    deps: GoogleDeps, workspace_id: uuid.UUID, connection_id: uuid.UUID
) -> GoogleConnection:
    """Read settings and decrypt the token for one operation. A deleted connection fails here."""
    async with tenant_scope(deps.session_factory, workspace_id) as session:
        row = await session.get(IntegrationConnection, connection_id)
        if row is None or row.credential_id is None or row.provider != deps.product.provider:
            raise CredentialRejected()
        try:
            secret = await deps.credentials.get(session, row.credential_id)
        except CredentialDecryptError as exc:
            raise CredentialRejected() from exc
        return GoogleConnection(
            connection_id=row.id,
            credential_id=row.credential_id,
            address=str(row.config["address"]),
            refresh_token=str(secret["refresh_token"]),
        )


async def with_api[T](
    deps: GoogleDeps,
    workspace_id: uuid.UUID,
    connection_id: uuid.UUID,
    operation: Callable[[GoogleApi, GoogleConnection], Awaitable[T]],
    timeout_seconds: float,
) -> T:
    connection = await load_connection(deps, workspace_id, connection_id)
    try:
        async with (
            asyncio.timeout(timeout_seconds),
            new_http_client(timeout_seconds=timeout_seconds, transport=deps.transport) as http,
        ):
            return await operation(new_api(deps, http, connection), connection)
    except TimeoutError as exc:
        raise ProviderTimeout() from exc
