"""Pipeline worker authentication.

This module authenticates the calls made to the analysis worker (Azure Durable
Functions app). When App Service Authentication guards the worker, each request
carries a Microsoft Entra ID access token for the worker app registration,
obtained with the backend's managed identity. Without a configured scope (local
development) requests go out unauthenticated, as before.
"""

from collections.abc import AsyncGenerator

import httpx
from azure.core.exceptions import ClientAuthenticationError
from azure.identity.aio import DefaultAzureCredential

from app.pipeline.config import pipeline_settings

_credential: DefaultAzureCredential | None = None


def _get_credential() -> DefaultAzureCredential:
    """Return the shared credential, created on first use.

    `DefaultAzureCredential` resolves the managed identity on App Service (set
    `AZURE_CLIENT_ID` for a user-assigned one) and caches tokens until they
    near expiry.
    """
    global _credential
    if _credential is None:
        _credential = DefaultAzureCredential()
    return _credential


class WorkerAuth(httpx.Auth):
    """Adds a bearer token for the worker app registration to each request."""

    def __init__(self, scope: str) -> None:
        self.scope = scope

    async def async_auth_flow(
        self, request: httpx.Request
    ) -> AsyncGenerator[httpx.Request, httpx.Response]:
        try:
            access_token = await _get_credential().get_token(self.scope)
        except ClientAuthenticationError as exc:
            # Surface as a transport failure so callers' httpx error handling
            # (502 / unknown status) covers a missing or misconfigured identity.
            raise httpx.RequestError(
                "Failed to acquire a token for the worker", request=request
            ) from exc
        request.headers["Authorization"] = f"Bearer {access_token.token}"
        yield request


def get_worker_auth() -> WorkerAuth | None:
    """Return the auth for worker calls, or None when no scope is configured.

    Returns:
        WorkerAuth | None: The auth to pass to `httpx.AsyncClient(auth=...)`.
    """
    scope = pipeline_settings.DURABLE_FUNCTIONS_AUTH_SCOPE
    return WorkerAuth(scope) if scope else None


async def close_worker_auth() -> None:
    """Close the shared credential, if it was created."""
    global _credential
    if _credential is not None:
        await _credential.close()
        _credential = None
