"""Unit tests for the pipeline utilities.

This module tests the streaming stages that materialize a source into blob
storage, and the sentinel that makes the materialization idempotent.
"""

import asyncio
import queue
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from stream_unzip import UnzipError

from app.pipeline.utils import (
    _drain_queue,
    mark_materialized,
    reuse_materialized,
    stream_download,
    stream_extract,
    stream_upload,
    stream_walk,
)
from tests.unit.pipeline.conftest import make_stream, make_zip

_PREFIX = "user/uid/00000000-0000-0000-0000-000000000000/src/project"


async def _collect(file_q: asyncio.Queue[tuple[str, bytes] | None]) -> dict[str, bytes]:
    """Drain a file queue up to its `None` flag."""
    files: dict[str, bytes] = {}
    while (item := await file_q.get()) is not None:
        files[item[0]] = item[1]
    return files


async def _extract(data: bytes) -> dict[str, bytes]:
    """Run `stream_extract` on a zip archive and return the queued files."""
    loop = asyncio.get_running_loop()
    chunk_q: queue.Queue[bytes | None] = queue.Queue()
    file_q: asyncio.Queue[tuple[str, bytes] | None] = asyncio.Queue()
    chunk_q.put(data)
    chunk_q.put(None)

    extract = loop.run_in_executor(None, stream_extract, chunk_q, file_q, loop, _PREFIX)
    files = await _collect(file_q)
    await extract
    return files


class TestDrainQueue:
    """`_drain_queue` — yield chunks until the `None` flag."""

    def test_stops_at_none(self) -> None:
        """Chunks are yielded in order and the `None` flag ends the stream."""
        chunk_q: queue.Queue[bytes | None] = queue.Queue()
        for chunk in (b"a", b"b", None, b"c"):
            chunk_q.put(chunk)

        assert list(_drain_queue(chunk_q)) == [b"a", b"b"]


class TestMarkMaterialized:
    """`mark_materialized` — write the sentinel next to the prefix."""

    async def test_uploads_sibling_sentinel(self, mock_container: MagicMock) -> None:
        """The sentinel is a sibling of the prefix, not a child of it."""
        await mark_materialized(mock_container, _PREFIX)

        mock_container.upload_blob.assert_awaited_once_with(
            f"{_PREFIX}.done", b"", overwrite=True
        )


class TestReuseMaterialized:
    """`reuse_materialized` — list a previous run's upload when complete."""

    async def test_missing_sentinel_reuses_nothing(
        self, mock_container: MagicMock
    ) -> None:
        """Without the sentinel, nothing is listed and nothing is reused."""
        assert await reuse_materialized(mock_container, _PREFIX) == []
        mock_container.list_blob_names.assert_not_called()

    async def test_sentinel_reuses_sorted_listing(
        self, mock_container: MagicMock, list_blobs: Callable[[list[str]], None]
    ) -> None:
        """With the sentinel, the files under the prefix are reused, sorted."""
        list_blobs([f"{_PREFIX}/b.java", f"{_PREFIX}/a.java"])

        reused = await reuse_materialized(mock_container, _PREFIX)

        assert reused == [f"{_PREFIX}/a.java", f"{_PREFIX}/b.java"]
        mock_container.list_blob_names.assert_called_once_with(
            name_starts_with=f"{_PREFIX}/"
        )

    async def test_sentinel_without_content_reuses_nothing(
        self, mock_container: MagicMock, list_blobs: Callable[[list[str]], None]
    ) -> None:
        """A sentinel over an empty prefix means materializing again."""
        list_blobs([])

        assert await reuse_materialized(mock_container, _PREFIX) == []


class TestStreamDownload:
    """`stream_download` — feed the blob chunks into the thread-safe queue."""

    async def test_puts_chunks_then_none(self) -> None:
        """Every chunk is queued, followed by the `None` flag."""
        chunk_q: queue.Queue[bytes | None] = queue.Queue()

        await stream_download(make_stream(b"abcdef", chunk_size=4), chunk_q)

        assert list(_drain_queue(chunk_q)) == [b"abcd", b"ef"]
        assert chunk_q.empty()


class TestStreamExtract:
    """`stream_extract` — unzip the stream into the upload queue."""

    async def test_queues_files_under_prefix(self) -> None:
        """Files are queued under the prefix, skipping dirs and `__MACOSX`."""
        archive = make_zip(
            {
                "src/": b"",
                "src/Main.java": b"class Main {}",
                "README.md": b"# readme",
                "__MACOSX/src/._Main.java": b"junk",
            }
        )

        files = await _extract(archive)

        assert files == {
            f"{_PREFIX}/src/Main.java": b"class Main {}",
            f"{_PREFIX}/README.md": b"# readme",
        }

    async def test_invalid_archive_raises_and_closes_queue(self) -> None:
        """A corrupt archive raises, after closing the upload queue."""
        with pytest.raises(UnzipError):
            await _extract(b"not a zip archive")


class TestStreamUpload:
    """`stream_upload` — upload every queued file until the `None` flag."""

    async def test_uploads_each_file(self, mock_container: MagicMock) -> None:
        """Each queued file is uploaded and its path returned, in order."""
        file_q: asyncio.Queue[tuple[str, bytes] | None] = asyncio.Queue()
        for item in (("a.java", b"a"), ("b.java", b"b"), None):
            await file_q.put(item)

        uploaded = await stream_upload(file_q, mock_container)

        assert uploaded == ["a.java", "b.java"]
        assert mock_container.upload_blob.await_count == 2


class TestStreamWalk:
    """`stream_walk` — queue every real file of a working tree."""

    async def test_prunes_git_and_skips_symlinks(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`.git` is pruned and symlinks are skipped, other files are queued."""
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git" / "HEAD").write_bytes(b"ref")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "Main.java").write_bytes(b"class Main {}")
        (tmp_path / "link.java").write_bytes(b"linked")
        monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "link.java")
        loop = asyncio.get_running_loop()
        file_q: asyncio.Queue[tuple[str, bytes] | None] = asyncio.Queue()

        walk = loop.run_in_executor(None, stream_walk, tmp_path, file_q, loop, _PREFIX)
        files = await _collect(file_q)
        await walk

        assert files == {f"{_PREFIX}/src/Main.java": b"class Main {}"}
