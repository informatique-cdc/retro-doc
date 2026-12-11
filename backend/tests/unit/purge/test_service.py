"""Unit tests for the purge service.

MongoDB runs on mongomock (partial unique indexes included). Azure AI Search
and Blob Storage are mocked.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError
from beanie import Document, PydanticObjectId

from app.chat.llm import CHECKPOINT_COLLECTION_NAME, CHECKPOINT_WRITES_COLLECTION_NAME
from app.chat.models import ChatMessageDocument, ChatThreadDocument
from app.deep_analysis.models import DeepAnalysisDocument
from app.docs.models import AnalysisStats, FileDocumentationDocument, RepoMetaDocument
from app.graphs.models import ASTDocument, CFGDocument, DFGDocument
from app.pipeline.models import PipelineRunDocument, PipelineStatus
from app.purge import service
from app.purge.config import purge_settings
from app.purge.service import (
    _delete_if_expired,
    expire_links,
    link_expires_at,
    purge,
    purge_orphan_repos,
    repair_counts,
    run_purge_loop,
    start_purge_loop,
    stop_purge_loop,
    sweep_blobs,
    sweep_mongo,
    sweep_search,
)
from app.repos.models import FileDocument, RepoDocument
from app.users.models import UserRepoDocument

_LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)


def _repo(*, user_count: int = 1, blob_path: str | None = None) -> RepoDocument:
    """An unsaved repository with a unique blob path."""
    return RepoDocument(
        repo_url="code.zip",
        blob_path=blob_path or f"user/u/{PydanticObjectId()}/src/code",
        analyzer_version="v1",
        user_count=user_count,
    )


def _link(
    repo: RepoDocument,
    *,
    user_id: str = "alice",
    created_at: datetime | None = None,
    renewed_at: datetime | None = None,
) -> UserRepoDocument:
    """An unsaved link from `user_id` to `repo`."""
    link = UserRepoDocument(
        name="repo",
        user_id=user_id,
        repo_id=repo.id,
        renewed_at=renewed_at,
    )
    if created_at is not None:
        link.created_at = created_at
    return link


async def _user_count(repo: RepoDocument) -> int:
    """The repository's stored `user_count`."""
    stored = await RepoDocument.get(repo.id)
    assert stored is not None
    return stored.user_count


@pytest.fixture(autouse=True)
def mock_reconcile(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Never reach the worker when settling in-flight runs."""
    mock = AsyncMock()
    monkeypatch.setattr(service, "reconcile_pipeline_run", mock)
    return mock


@pytest.fixture
def mock_wait(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Skip the wait before recounting."""
    mock = AsyncMock()
    monkeypatch.setattr(service, "_wait_before_recount", mock)
    return mock


class TestLinkExpiresAt:
    """`link_expires_at` — when a link becomes eligible for expiry."""

    @pytest.mark.parametrize(
        "renewed_at",
        [
            pytest.param(None, id="from-creation"),
            pytest.param(datetime(2030, 1, 1, tzinfo=UTC), id="from-renewal"),
        ],
    )
    def test_link_expires_at_counts_from_the_clock_start(
        self, renewed_at: datetime | None
    ) -> None:
        """The clock starts at `renewed_at`, else at `created_at`."""
        link = _link(_repo(), created_at=_LONG_AGO, renewed_at=renewed_at)

        expected = (renewed_at or _LONG_AGO) + timedelta(
            days=purge_settings.PURGE_LINK_EXPIRY_DAYS
        )
        assert link_expires_at(link) == expected

    def test_link_expires_at_is_none_when_disabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No expiry when `PURGE_LINK_EXPIRY_DAYS` is 0."""
        monkeypatch.setattr(purge_settings, "PURGE_LINK_EXPIRY_DAYS", 0)

        assert link_expires_at(_link(_repo())) is None


class TestExpireLinks:
    """`expire_links` — remove links past their retention."""

    async def test_expire_links_removes_an_old_link_and_releases_it(self) -> None:
        """The link goes, the count drops, and the user's threads go with it."""
        repo = await _repo(user_count=1).insert()
        link = await _link(repo, created_at=_LONG_AGO).insert()
        thread = await ChatThreadDocument(
            user_id=link.user_id, repo_id=repo.id, title="t"
        ).insert()

        await expire_links()

        assert await UserRepoDocument.get(link.id) is None
        assert await _user_count(repo) == 0
        assert await ChatThreadDocument.get(thread.id) is None

    @pytest.mark.parametrize(
        ("created_at", "renewed_at"),
        [
            pytest.param(None, None, id="fresh"),
            pytest.param(_LONG_AGO, datetime.now(UTC), id="renewed"),
        ],
    )
    async def test_expire_links_keeps_a_link_within_retention(
        self, created_at: datetime | None, renewed_at: datetime | None
    ) -> None:
        """A fresh link and a recently renewed old link are both kept."""
        repo = await _repo().insert()
        link = await _link(repo, created_at=created_at, renewed_at=renewed_at).insert()

        await expire_links()

        assert await UserRepoDocument.get(link.id) is not None

    async def test_expire_links_is_skipped_when_disabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With expiry disabled, even an ancient link is kept."""
        monkeypatch.setattr(purge_settings, "PURGE_LINK_EXPIRY_DAYS", 0)
        repo = await _repo().insert()
        link = await _link(repo, created_at=_LONG_AGO).insert()

        await expire_links()

        assert await UserRepoDocument.get(link.id) is not None


class TestDeleteIfExpired:
    """`_delete_if_expired` — the conditional delete arbitrating renewals."""

    async def test_delete_if_expired_loses_to_a_renewal_since_the_scan(
        self,
    ) -> None:
        """A link renewed after it was scanned no longer matches, so it is kept."""
        repo = await _repo().insert()
        scanned = await _link(repo, created_at=_LONG_AGO).insert()
        cutoff = datetime.now(UTC) - timedelta(days=1)
        renewed = scanned.model_copy(update={"renewed_at": datetime.now(UTC)})
        await renewed.save()

        assert await _delete_if_expired(scanned, cutoff) is False
        assert await UserRepoDocument.get(scanned.id) is not None

    async def test_delete_if_expired_deletes_a_still_expired_link(self) -> None:
        """A link still past the cutoff is deleted, and the caller is told so."""
        repo = await _repo().insert()
        link = await _link(repo, created_at=_LONG_AGO).insert()
        cutoff = datetime.now(UTC) - timedelta(days=1)

        assert await _delete_if_expired(link, cutoff) is True
        assert await UserRepoDocument.get(link.id) is None


class TestRepairCounts:
    """`repair_counts` — reset counts a crash left with no link."""

    async def test_repair_counts_resets_a_linkless_count(
        self, mock_wait: AsyncMock
    ) -> None:
        """A count with no link behind it, unchanged after the wait, goes to 0."""
        repo = await _repo(user_count=1).insert()

        await repair_counts()

        assert await _user_count(repo) == 0
        mock_wait.assert_awaited_once()

    async def test_repair_counts_keeps_a_linked_repo(
        self, mock_wait: AsyncMock
    ) -> None:
        """A repository with a link is not a suspect, so there is no wait."""
        repo = await _repo(user_count=1).insert()
        await _link(repo).insert()

        await repair_counts()

        assert await _user_count(repo) == 1
        mock_wait.assert_not_awaited()

    async def test_repair_counts_spares_a_join_completed_during_the_wait(
        self, mock_wait: AsyncMock
    ) -> None:
        """A link inserted while waiting means a join was in progress."""
        repo = await _repo(user_count=1).insert()

        async def _join() -> None:
            await _link(repo).insert()

        mock_wait.side_effect = _join

        await repair_counts()

        assert await _user_count(repo) == 1

    async def test_repair_counts_spares_a_count_that_moved_during_the_wait(
        self, mock_wait: AsyncMock
    ) -> None:
        """A count that changed while waiting is not overwritten."""
        repo = await _repo(user_count=1).insert()

        async def _increment() -> None:
            await repo.set({RepoDocument.user_count: 2})

        mock_wait.side_effect = _increment

        await repair_counts()

        assert await _user_count(repo) == 2


class TestPurgeOrphanRepos:
    """`purge_orphan_repos` — hard-delete repositories nobody holds."""

    async def test_purge_orphan_repos_deletes_a_zero_count_repo(
        self, mock_reconcile: AsyncMock
    ) -> None:
        """The repository row goes once its in-flight slot is claimed."""
        repo = await _repo(user_count=0).insert()

        await purge_orphan_repos()

        assert await RepoDocument.get(repo.id) is None
        mock_reconcile.assert_awaited_once_with(repo.id)

    @pytest.mark.parametrize(
        ("user_count", "run_status"),
        [
            pytest.param(1, None, id="held"),
            pytest.param(0, PipelineStatus.PENDING, id="run-pending"),
            pytest.param(0, PipelineStatus.RUNNING, id="run-running"),
        ],
    )
    async def test_purge_orphan_repos_keeps_the_repo(
        self, user_count: int, run_status: PipelineStatus | None
    ) -> None:
        """A held repository, or one with an analysis in flight, is kept."""
        repo = await _repo(user_count=user_count).insert()
        if run_status is not None:
            await PipelineRunDocument(repo_id=repo.id, status=run_status).insert()

        await purge_orphan_repos()

        assert await RepoDocument.get(repo.id) is not None


_REPO_CHILD_FACTORIES: list[Any] = [
    pytest.param(lambda r: FileDocument(repo_id=r, path="a"), id="file"),
    pytest.param(
        lambda r: FileDocumentationDocument(
            repo_id=r, file_id=PydanticObjectId(), content=""
        ),
        id="file-documentation",
    ),
    pytest.param(
        lambda r: RepoMetaDocument(repo_id=r, content="", stats=AnalysisStats()),
        id="repo-meta",
    ),
    pytest.param(
        lambda r: ASTDocument(repo_id=r, file_id=PydanticObjectId(), content={}),
        id="ast",
    ),
    pytest.param(
        lambda r: CFGDocument(repo_id=r, file_id=PydanticObjectId(), content={}),
        id="cfg",
    ),
    pytest.param(
        lambda r: DFGDocument(repo_id=r, file_id=PydanticObjectId(), content={}),
        id="dfg",
    ),
    pytest.param(
        lambda r: PipelineRunDocument(repo_id=r, status=PipelineStatus.COMPLETED),
        id="pipeline-run",
    ),
    pytest.param(
        lambda r: UserRepoDocument(name="repo", user_id="alice", repo_id=r),
        id="user-repo",
    ),
]


class TestSweepMongo:
    """`sweep_mongo` — delete documents whose parent is gone."""

    @pytest.mark.parametrize("make_child", _REPO_CHILD_FACTORIES)
    async def test_sweep_mongo_removes_children_of_deleted_repos(
        self, make_child: Callable[[PydanticObjectId], Document]
    ) -> None:
        """A missing repository's child goes, while a live one's stays."""
        live = await _repo().insert()
        kept = await make_child(live.id).insert()  # type: ignore[arg-type]
        swept = await make_child(PydanticObjectId()).insert()

        await sweep_mongo()

        assert await type(kept).get(kept.id) is not None
        assert await type(swept).get(swept.id) is None

    async def test_sweep_mongo_keeps_children_created_mid_sweep(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A repository created after its parents were read keeps its children."""
        created: list[UserRepoDocument] = []
        read_repo_ids = RepoDocument.distinct

        async def _distinct_then_create(*args: Any, **kwargs: Any) -> list[Any]:
            repo_ids = await read_repo_ids(*args, **kwargs)
            if not created:
                repo = await _repo().insert()
                created.append(await _link(repo).insert())
            return repo_ids

        monkeypatch.setattr(RepoDocument, "distinct", _distinct_then_create)

        await sweep_mongo()

        assert await UserRepoDocument.get(created[0].id) is not None

    async def test_sweep_mongo_removes_the_unlinked_chain(self) -> None:
        """Threads and analyses without a link go, with their messages and checkpoints."""
        repo = await _repo().insert()
        await _link(repo, user_id="alice").insert()
        kept = await ChatThreadDocument(
            user_id="alice", repo_id=repo.id, title="kept"
        ).insert()
        swept = await ChatThreadDocument(
            user_id="bob", repo_id=repo.id, title="swept"
        ).insert()
        swept_analysis = await DeepAnalysisDocument(
            user_id="bob", repo_id=repo.id, query="q"
        ).insert()
        kept_message = await ChatMessageDocument(
            thread_id=kept.id, role="human", content="hi"
        ).insert()
        swept_message = await ChatMessageDocument(
            thread_id=swept.id, role="human", content="hi"
        ).insert()
        database = ChatThreadDocument.get_pymongo_collection().database
        for name in (CHECKPOINT_COLLECTION_NAME, CHECKPOINT_WRITES_COLLECTION_NAME):
            await database[name].insert_many(
                [{"thread_id": str(kept.id)}, {"thread_id": str(swept.id)}]
            )

        await sweep_mongo()

        assert await ChatThreadDocument.get(kept.id) is not None
        assert await ChatThreadDocument.get(swept.id) is None
        assert await DeepAnalysisDocument.get(swept_analysis.id) is None
        assert await ChatMessageDocument.get(kept_message.id) is not None
        assert await ChatMessageDocument.get(swept_message.id) is None
        for name in (CHECKPOINT_COLLECTION_NAME, CHECKPOINT_WRITES_COLLECTION_NAME):
            assert await database[name].distinct("thread_id") == [str(kept.id)]


class _AsyncList:
    """An async iterable over fixed items, standing in for an Azure pager."""

    def __init__(self, items: list[Any], facets: dict[str, Any] | None = None):
        self._items = items
        self.get_facets = AsyncMock(return_value=facets)

    def __aiter__(self) -> AsyncIterator[Any]:
        async def _gen() -> AsyncIterator[Any]:
            for item in self._items:
                yield item

        return _gen()


class TestSweepSearch:
    """`sweep_search` — delete chunks whose repository is gone."""

    async def test_sweep_search_deletes_only_orphan_repos_chunks(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Chunks of a missing repository are deleted batch by batch."""
        live = await _repo().insert()
        gone = str(PydanticObjectId())
        client = MagicMock()
        client.search = AsyncMock(
            side_effect=[
                _AsyncList(
                    [],
                    facets={"repo_id": [{"value": str(live.id)}, {"value": gone}]},
                ),
                _AsyncList([{"id": "c1"}, {"id": "c2"}]),
                _AsyncList([]),
            ]
        )
        client.delete_documents = AsyncMock()
        monkeypatch.setattr(
            service, "get_vectorstore", lambda: MagicMock(async_client=client)
        )

        await sweep_search()

        client.delete_documents.assert_awaited_once_with(
            documents=[{"id": "c1"}, {"id": "c2"}]
        )
        assert client.search.await_args_list[1].kwargs["filter"] == (
            f"repo_id eq '{gone}'"
        )


def _blob(name: str, *, age: timedelta = timedelta(days=30)) -> MagicMock:
    """A listed blob, `age` old."""
    blob = MagicMock()
    blob.name = name
    blob.last_modified = datetime.now(UTC) - age
    return blob


_ROOT = "git/h/c/src/repo"


class TestSweepBlobs:
    """`sweep_blobs` — delete source no repository points at."""

    @pytest.fixture
    def container(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        """A mocked container whose listed blobs tests set on `listed`."""
        container = MagicMock()
        container.listed = {"user/": [], "git/": []}
        container.list_blobs = lambda name_starts_with: _AsyncList(
            container.listed[name_starts_with]
        )
        container.delete_blob = AsyncMock()
        monkeypatch.setattr(service, "get_container_client", lambda: container)
        return container

    async def test_sweep_blobs_deletes_an_orphan_root_sentinel_first(
        self, container: MagicMock
    ) -> None:
        """The sentinel goes before any file, then each file conditionally."""
        container.listed["git/"] = [_blob(f"{_ROOT}/a.py"), _blob(f"{_ROOT}.done")]

        await sweep_blobs()

        calls = container.delete_blob.await_args_list
        assert [call.args for call in calls] == [
            (f"{_ROOT}.done",),
            (f"{_ROOT}/a.py",),
        ]
        assert "if_unmodified_since" in calls[1].kwargs

    @pytest.mark.parametrize(
        ("live_blob_path", "blobs"),
        [
            pytest.param(
                "user/u/x/src/code",
                [_blob("user/u/x/src/code.zip"), _blob("user/u/x/src/code/a.py")],
                id="live-root",
            ),
            pytest.param(
                None,
                [_blob("user/u/x/src/code.zip", age=timedelta())],
                id="young-upload",
            ),
        ],
    )
    async def test_sweep_blobs_deletes_nothing(
        self,
        container: MagicMock,
        live_blob_path: str | None,
        blobs: list[MagicMock],
    ) -> None:
        """A root a repository points at, and a fresh upload, are never touched."""
        if live_blob_path is not None:
            await _repo(blob_path=live_blob_path).insert()
        container.listed["user/"] = blobs

        await sweep_blobs()

        container.delete_blob.assert_not_awaited()

    async def test_sweep_blobs_keeps_a_root_reacquired_after_the_sentinel(
        self, container: MagicMock
    ) -> None:
        """A repository created on the root meanwhile keeps its files."""
        container.listed["git/"] = [_blob(f"{_ROOT}/a.py")]

        async def _reacquire(name: str, **_: Any) -> None:
            await _repo(blob_path=_ROOT).insert()

        container.delete_blob.side_effect = _reacquire

        await sweep_blobs()

        container.delete_blob.assert_awaited_once_with(f"{_ROOT}.done")

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(ResourceModifiedError("412"), id="rewritten"),
            pytest.param(ResourceNotFoundError("404"), id="vanished"),
        ],
    )
    async def test_sweep_blobs_skips_a_failing_blob_and_continues(
        self, container: MagicMock, error: Exception
    ) -> None:
        """A blob rewritten (or already gone) since the cutoff is skipped."""
        container.listed["git/"] = [_blob(f"{_ROOT}/a.py"), _blob(f"{_ROOT}/b.py")]
        container.delete_blob.side_effect = [None, error, None]

        await sweep_blobs()

        assert [call.args for call in container.delete_blob.await_args_list] == [
            (f"{_ROOT}.done",),
            (f"{_ROOT}/a.py",),
            (f"{_ROOT}/b.py",),
        ]


class TestPurge:
    """`purge` and `run_purge_loop` — one run, and the schedule."""

    async def test_purge_runs_every_stage_despite_a_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A failing stage is logged and the next ones still run."""
        names = [
            "expire_links",
            "repair_counts",
            "purge_orphan_repos",
            "sweep_mongo",
            "sweep_search",
            "sweep_blobs",
        ]
        mocks = {name: AsyncMock(__name__=name) for name in names}
        mocks["expire_links"].side_effect = RuntimeError("boom")
        for name, mock in mocks.items():
            monkeypatch.setattr(service, name, mock)

        await purge()

        for mock in mocks.values():
            mock.assert_awaited_once()

    async def test_purge_removes_a_shared_repo_after_its_last_holder(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Alice's link expires first, then Bob's, and only then the repo goes."""
        monkeypatch.setattr(service, "sweep_search", AsyncMock(__name__="s"))
        monkeypatch.setattr(service, "sweep_blobs", AsyncMock(__name__="b"))
        repo = await _repo(user_count=2).insert()
        await _link(repo, user_id="alice", created_at=_LONG_AGO).insert()
        bob = await _link(repo, user_id="bob").insert()
        artifact = await FileDocument(repo_id=repo.id, path="a").insert()

        await purge()

        assert await _user_count(repo) == 1

        await bob.set({UserRepoDocument.created_at: _LONG_AGO})

        await purge()

        assert await RepoDocument.get(repo.id) is None
        assert await FileDocument.get(artifact.id) is None
        assert await PipelineRunDocument.find_all().to_list() == []

    async def test_run_purge_loop_sleeps_until_the_next_cron_time(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Each iteration waits for the next `PURGE_CRON` time, then purges."""
        monkeypatch.setattr(purge_settings, "PURGE_CRON", "* * * * *")
        mock_sleep = AsyncMock()
        monkeypatch.setattr(asyncio, "sleep", mock_sleep)
        mock_purge = AsyncMock(side_effect=[None, asyncio.CancelledError()])
        monkeypatch.setattr(service, "purge", mock_purge)

        with pytest.raises(asyncio.CancelledError):
            await run_purge_loop()

        assert mock_purge.await_count == 2
        for call in mock_sleep.await_args_list:
            assert 0 <= call.args[0] <= 60


class TestPurgeLoopLifecycle:
    """`start_purge_loop` / `stop_purge_loop` — run the loop for the app's lifetime."""

    async def test_purge_loop_runs_until_stopped(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The started loop runs and is cancelled when stopped."""
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def _loop() -> None:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise

        monkeypatch.setattr(service, "run_purge_loop", _loop)

        start_purge_loop()
        await started.wait()
        await stop_purge_loop()

        assert cancelled.is_set()

    async def test_stop_purge_loop_without_start_is_a_no_op(self) -> None:
        """Stopping a loop that never started does nothing."""
        await stop_purge_loop()
