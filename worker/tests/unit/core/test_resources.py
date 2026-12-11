"""Unit tests for lazy resource initialization.

This module tests that resources are initialized once, in order, and that a
failed initialization is retried by the next call.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core import resources


@pytest.fixture
def inits(monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
    """Patch the three initializers and reset the ready flag."""
    mocks: dict[str, MagicMock] = {
        "init_blob_storage": AsyncMock(),
        "init_database": AsyncMock(),
        "init_vectorstore": MagicMock(),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(resources, name, mock)
    monkeypatch.setattr(resources, "_ready", False)
    return mocks


class TestEnsureResources:
    """`ensure_resources` — initialize every resource once, before first use."""

    async def test_concurrent_calls_initialize_once(
        self, inits: dict[str, MagicMock]
    ) -> None:
        """Concurrent first calls run each initializer exactly once."""

        async def _yield() -> None:
            await asyncio.sleep(0)

        # Yield mid-init so the second call really waits on the lock.
        inits["init_blob_storage"].side_effect = _yield
        await asyncio.gather(resources.ensure_resources(), resources.ensure_resources())
        await resources.ensure_resources()

        for mock in inits.values():
            mock.assert_called_once()

    async def test_failure_is_raised_and_retried(
        self, inits: dict[str, MagicMock]
    ) -> None:
        """A failed initialization propagates and the next call retries it."""
        inits["init_database"].side_effect = [RuntimeError("down"), None]

        with pytest.raises(RuntimeError, match="down"):
            await resources.ensure_resources()
        inits["init_vectorstore"].assert_not_called()

        await resources.ensure_resources()

        assert inits["init_database"].call_count == 2
        inits["init_vectorstore"].assert_called_once()
