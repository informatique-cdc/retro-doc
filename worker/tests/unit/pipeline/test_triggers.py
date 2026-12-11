"""Unit tests for the pipeline triggers.

This module tests the `POST /pipeline` trigger with the durable client mocked.
"""

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.functions import HttpRequest, HttpResponse

from app.pipeline.triggers import start_analysis

_start_analysis = start_analysis.build().get_user_function().client_function

_VALID_BODY: dict[str, Any] = {
    "source": "zip",
    "blob_path": "user/uid/00000000-0000-0000-0000-000000000000/src/project.zip",
    "languages": ["java"],
    "repo_id": "000000000000000000000001",
    "instance_id": "000000000000000000000003",
}


def _request(body: bytes) -> HttpRequest:
    """Build a `POST /api/pipeline` request carrying `body`."""
    return HttpRequest(method="POST", url="/api/pipeline", body=body)


@pytest.fixture
def mock_client() -> MagicMock:
    """A durable client stand-in answering with a check-status response."""
    client = MagicMock()
    client.start_new = AsyncMock()
    client.create_check_status_response.return_value = HttpResponse(status_code=202)
    return client


class TestStartAnalysisEndpoint:
    """`POST /pipeline` — validate a request and start the orchestration."""

    async def test_starts_orchestration_with_instance_id(
        self, mock_client: MagicMock
    ) -> None:
        """A valid request starts `analyze` under the caller's instance id."""
        resp = await _start_analysis(
            _request(json.dumps(_VALID_BODY).encode()), mock_client
        )

        assert resp.status_code == 202
        mock_client.start_new.assert_awaited_once()
        call = mock_client.start_new.await_args
        assert call.args == ("analyze",)
        assert call.kwargs["instance_id"] == _VALID_BODY["instance_id"]
        assert call.kwargs["client_input"]["languages"] == ["java"]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(b"not json", id="malformed-json"),
            pytest.param(
                json.dumps({**_VALID_BODY, "repo_id": None}).encode(),
                id="ill-typed-field",
            ),
            pytest.param(
                json.dumps({**_VALID_BODY, "source": "git"}).encode(),
                id="git-without-repo-url",
            ),
        ],
    )
    async def test_malformed_request_returns_400(
        self, mock_client: MagicMock, body: bytes
    ) -> None:
        """A malformed or ill-typed request is rejected with 400."""
        resp = await _start_analysis(_request(body), mock_client)

        assert resp.status_code == 400
        mock_client.start_new.assert_not_awaited()

    async def test_unsupported_language_returns_422(
        self, mock_client: MagicMock
    ) -> None:
        """A well-formed request for an unsupported language is rejected with 422."""
        body = {**_VALID_BODY, "languages": ["java", "cobol"]}

        resp = await _start_analysis(_request(json.dumps(body).encode()), mock_client)

        assert resp.status_code == 422
        assert resp.get_body() == b"Unsupported language(s): cobol"
        mock_client.start_new.assert_not_awaited()
