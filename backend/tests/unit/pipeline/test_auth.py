"""Unit tests for the pipeline worker authentication.

This module tests that worker calls carry a managed identity token when a scope
is configured, go out unauthenticated otherwise, and that a credential failure
surfaces as an httpx error the services already handle.
"""

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from azure.core.exceptions import ClientAuthenticationError

from app.pipeline import auth, service
from app.pipeline.auth import WorkerAuth, close_worker_auth, get_worker_auth
from app.pipeline.config import pipeline_settings
from tests.unit.mocks.httpx_client import mock_httpx_client

_SCOPE = "api://worker-app/.default"


def _install_credential(monkeypatch: pytest.MonkeyPatch, credential: AsyncMock) -> None:
    """Make `credential` the shared credential for the test."""
    monkeypatch.setattr(auth, "_credential", credential)


def _worker_client(worker_auth: WorkerAuth | None) -> httpx.AsyncClient:
    """Build a client whose transport echoes the Authorization header."""

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"authorization": request.headers.get("Authorization")}
        )

    return httpx.AsyncClient(
        base_url="https://fake-durable.example.com",
        auth=worker_auth,
        transport=httpx.MockTransport(_handler),
    )


class TestGetWorkerAuth:
    """Select the worker auth from the configured scope."""

    def test_none_without_scope(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No scope (local development) means no auth."""
        monkeypatch.setattr(pipeline_settings, "DURABLE_FUNCTIONS_AUTH_SCOPE", None)

        assert get_worker_auth() is None

    def test_worker_auth_with_scope(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A configured scope yields a `WorkerAuth` for that scope."""
        monkeypatch.setattr(pipeline_settings, "DURABLE_FUNCTIONS_AUTH_SCOPE", _SCOPE)

        worker_auth = get_worker_auth()

        assert isinstance(worker_auth, WorkerAuth)
        assert worker_auth.scope == _SCOPE


class TestWorkerAuth:
    """Attach the managed identity token to worker requests."""

    async def test_adds_bearer_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The token for the configured scope is sent as a bearer token."""
        credential = AsyncMock()
        credential.get_token.return_value = MagicMock(token="worker-token")
        _install_credential(monkeypatch, credential)

        async with _worker_client(WorkerAuth(_SCOPE)) as client:
            response = await client.get("/api/version")

        credential.get_token.assert_awaited_once_with(_SCOPE)
        assert response.json() == {"authorization": "Bearer worker-token"}

    async def test_no_auth_sends_no_header(self) -> None:
        """Without auth the request carries no Authorization header."""
        async with _worker_client(None) as client:
            response = await client.get("/api/version")

        assert response.json() == {"authorization": None}

    async def test_credential_failure_raises_httpx_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A credential failure is raised as an `httpx.RequestError`."""
        credential = AsyncMock()
        credential.get_token.side_effect = ClientAuthenticationError("no identity")
        _install_credential(monkeypatch, credential)

        async with _worker_client(WorkerAuth(_SCOPE)) as client:
            with pytest.raises(httpx.RequestError):
                await client.get("/api/version")


class TestServiceWiring:
    """Worker calls are built with the worker auth."""

    async def test_probe_passes_worker_auth(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The instance probe hands `get_worker_auth()` to its client."""
        monkeypatch.setattr(pipeline_settings, "DURABLE_FUNCTIONS_AUTH_SCOPE", _SCOPE)
        client_factory = MagicMock(
            return_value=mock_httpx_client({"runtimeStatus": "Running"})
        )
        monkeypatch.setattr(httpx, "AsyncClient", client_factory)

        assert await service._probe_instance("run-id") == "Running"

        worker_auth = client_factory.call_args.kwargs["auth"]
        assert isinstance(worker_auth, WorkerAuth)
        assert worker_auth.scope == _SCOPE


class TestCloseWorkerAuth:
    """Release the shared credential on shutdown."""

    async def test_closes_created_credential(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A created credential is closed and forgotten."""
        credential = AsyncMock()
        _install_credential(monkeypatch, credential)

        await close_worker_auth()

        credential.close.assert_awaited_once()
        assert auth._credential is None

    async def test_noop_without_credential(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Nothing to close when no worker call was authenticated."""
        _install_credential(monkeypatch, None)  # type: ignore[arg-type]

        await close_worker_auth()

        assert auth._credential is None
