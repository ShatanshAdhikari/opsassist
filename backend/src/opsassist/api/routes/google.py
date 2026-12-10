"""Connect a person's own Google products, Gmail and Calendar. Each route acts only on the
caller's own connection.

Every product has the same four routes under `/connections/<key>`, and Google sends the browser
back to one shared callback, which finds the product from the sign-in state.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from opsassist.api.deps import ContainerDep, CurrentUser, WorkspaceContext, WorkspaceDep
from opsassist.container import Container
from opsassist.errors import NotFound, ToolUnavailable
from opsassist.identity.permissions import Permission
from opsassist.integrations import google_connections as service
from opsassist.integrations.google_deps import GoogleDeps
from opsassist.integrations.google_oauth import AuthorizationFailed
from opsassist.models import IntegrationConnection, ToolServer, utcnow
from opsassist.observability import get_logger
from opsassist.tools.base import ServerHealth, ToolProviderError

router = APIRouter(tags=["google"])
log = get_logger("opsassist.google")

_FIELD_CHARS = 2048
# Codes meaning Google could not be asked, so nothing about the sign-in is known.
_UNREACHED = {"server_unavailable", "timeout", "rate_limited"}


class GoogleStatusOut(BaseModel):
    configured: bool
    connected: bool
    connection_id: uuid.UUID | None = None
    address: str | None = None
    health: str | None = None
    last_error_code: str | None = None
    last_verified_at: datetime | None = None


class AuthorizeOut(BaseModel):
    authorization_url: str


class VerifyOut(BaseModel):
    verified: bool
    code: str | None


class DisconnectOut(BaseModel):
    revoked_at_provider: bool


def _add_product_routes(key: str) -> None:
    """`key` is both the URL segment and the Container attribute holding the product's deps."""
    path = f"/api/v1/workspaces/{{workspace_id}}/connections/{key}"

    def deps_of(container: Container) -> GoogleDeps:
        deps: GoogleDeps = getattr(container, key)
        return deps

    async def own(
        ctx: WorkspaceContext,
    ) -> tuple[GoogleDeps, tuple[IntegrationConnection, ToolServer]]:
        deps = deps_of(ctx.container)
        found = await service.own_connection(deps, ctx.workspace_id, ctx.user.id)
        if found is None:
            raise NotFound(f"{deps.product.label} is not connected")
        return deps, found

    async def status_of_own(ctx: WorkspaceDep) -> GoogleStatusOut:
        ctx.require(Permission.TOOLS_INVOKE)
        deps = deps_of(ctx.container)
        configured = service.is_configured(deps)
        found = await service.own_connection(deps, ctx.workspace_id, ctx.user.id)
        if found is None:
            return GoogleStatusOut(configured=configured, connected=False)
        connection, server = found
        return GoogleStatusOut(
            configured=configured,
            connected=True,
            connection_id=connection.id,
            address=connection.config.get("address"),
            health=server.health,
            last_error_code=server.last_error_code,
            last_verified_at=connection.last_verified_at,
        )

    async def authorize(ctx: WorkspaceDep) -> AuthorizeOut:
        ctx.require(Permission.TOOLS_INVOKE)
        url = await service.start_authorization(
            deps_of(ctx.container), user_id=ctx.user.id, workspace_id=ctx.workspace_id
        )
        return AuthorizeOut(authorization_url=url)

    async def verify_own(ctx: WorkspaceDep) -> VerifyOut:
        ctx.require(Permission.TOOLS_INVOKE)
        deps, (connection, server) = await own(ctx)
        provider = deps.product.make_provider(deps, ctx.workspace_id, connection.id)
        code: str | None = None
        try:
            await provider.verify(
                timeout_seconds=ctx.container.settings.tool_default_timeout_seconds
            )
        except ToolProviderError as exc:
            code = exc.code
        if code in _UNREACHED:
            raise ToolUnavailable(
                f"{deps.product.label} could not be reached, so nothing was verified",
                details={"code": code},
            )
        async with ctx.tx() as session:
            stored_server = await session.get(type(server), server.id)
            stored_connection = await session.get(type(connection), connection.id)
            if stored_server is None or stored_connection is None:
                raise NotFound(f"{deps.product.label} is not connected")
            now = utcnow()
            stored_server.last_checked_at = now
            stored_server.last_error_code = code
            stored_server.health = ServerHealth.UNAVAILABLE if code else ServerHealth.HEALTHY
            if code is None:
                stored_connection.last_verified_at = now
        return VerifyOut(verified=code is None, code=code)

    async def disconnect_own(ctx: WorkspaceDep, force: bool = False) -> DisconnectOut:
        ctx.require(Permission.TOOLS_INVOKE)
        deps, (connection, _server) = await own(ctx)
        revoked = await service.disconnect(
            deps,
            workspace_id=ctx.workspace_id,
            actor_user_id=ctx.user.id,
            connection_id=connection.id,
            force=force,
        )
        return DisconnectOut(revoked_at_provider=revoked)

    routes: list[tuple[str, str, Callable[..., Awaitable[BaseModel]]]] = [
        ("GET", path, status_of_own),
        ("POST", f"{path}/authorize", authorize),
        ("POST", f"{path}/verify", verify_own),
        ("DELETE", path, disconnect_own),
    ]
    for method, route_path, endpoint in routes:
        router.add_api_route(
            route_path, endpoint, methods=[method], name=f"{key}_{endpoint.__name__}"
        )


for _key in ("gmail", "calendar"):
    _add_product_routes(_key)


@router.get("/api/v1/oauth/google/callback")
async def callback(
    user: CurrentUser,
    container: ContainerDep,
    state: Annotated[str, Query(max_length=_FIELD_CHARS)] = "",
    code: Annotated[str, Query(max_length=_FIELD_CHARS)] = "",
    error: Annotated[str, Query(max_length=_FIELD_CHARS)] = "",
) -> RedirectResponse:
    """Google sends the browser here. The result returns as a fixed code, never request text."""
    products = container.google_products()
    key = "gmail"
    result = "connected"
    provider = await service.pending_provider(container.gmail, state) if state else None
    match = next((k for k, deps in products.items() if deps.product.provider == provider), None)
    if match is not None:
        key = match
    if error or not code or not state:
        result = "denied"
    elif match is None:
        result = "invalid_state"
    else:
        try:
            await service.complete_authorization(
                products[key], state=state, code=code, user_id=user.id
            )
        except AuthorizationFailed as exc:
            log.warning("google_authorization_failed", product=key, code=exc.code)
            result = exc.code
    query = urlencode({"screen": "integrations", key: result})
    return RedirectResponse(f"/?{query}", status_code=status.HTTP_303_SEE_OTHER)
