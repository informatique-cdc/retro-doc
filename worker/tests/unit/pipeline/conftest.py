"""Unit test configuration for pipeline.

This module provides a blob container stand-in and zip builders shared by
several pipeline test modules.
"""

import io
import zipfile
from collections.abc import AsyncIterator, Callable
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.storage.blob.aio import ContainerClient


def make_zip(files: dict[str, bytes]) -> bytes:
    """Build an in-memory zip archive holding `files`, keyed by entry name."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def make_stream(data: bytes, chunk_size: int = 64) -> MagicMock:
    """Build a blob download stream yielding `data` in chunks."""

    async def _chunks() -> AsyncIterator[bytes]:
        for start in range(0, len(data), chunk_size):
            yield data[start : start + chunk_size]

    stream = MagicMock()
    stream.chunks = _chunks
    stream.readall = AsyncMock(return_value=data)
    return stream


@pytest.fixture
def mock_container() -> MagicMock:
    """A `ContainerClient` stand-in with no sentinel and no blob listed."""
    container = MagicMock(spec=ContainerClient)
    container.upload_blob = AsyncMock()
    container.download_blob = AsyncMock()
    container.get_blob_client.return_value.exists = AsyncMock(return_value=False)
    container.list_blob_names = MagicMock(side_effect=lambda **_kwargs: _aiter([]))
    return container


@pytest.fixture
def list_blobs(mock_container: MagicMock) -> Callable[[list[str]], None]:
    """Mark the container as materialized and make it list `names`."""

    def _install(names: list[str]) -> None:
        mock_container.get_blob_client.return_value.exists.return_value = True
        mock_container.list_blob_names.side_effect = lambda **_kwargs: _aiter(names)

    return _install


async def _aiter(items: list[str]) -> AsyncIterator[str]:
    """Yield `items` asynchronously, like the SDK's async pagers."""
    for item in items:
        yield item
