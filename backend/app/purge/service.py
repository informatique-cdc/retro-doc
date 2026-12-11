"""Purge service.

This module expires user links, hard-deletes repositories nobody holds, and
sweeps every artifact whose parent no longer exists, in MongoDB, Azure AI
Search and Blob Storage.

Every delete path removes the parent first, so the sweeps are what makes the
deletion complete: creation always writes the parent before its children, so a
child without a parent is garbage. A repo comes before its links, runs,
artifacts and chunks, a link before its threads and analyses, and a thread
before its messages and checkpoints. The
one exception is an uploaded zip, written before its repository row, which the
blob sweep covers with `_BLOB_GRACE`.
"""

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError
from azure.storage.blob.aio import ContainerClient
from beanie import Document
from beanie.operators import GT, LT, LTE, And, Eq, In, Or, Set
from cronsim import CronSim
from loguru import logger
from pymongo.errors import DuplicateKeyError

from app.chat.llm import CHECKPOINT_COLLECTION_NAME, CHECKPOINT_WRITES_COLLECTION_NAME
from app.chat.models import ChatMessageDocument, ChatThreadDocument
from app.chat.vectorstore import get_vectorstore
from app.core.blob_storage import get_container_client
from app.deep_analysis.models import DeepAnalysisDocument
from app.docs.models import FileDocumentationDocument, RepoMetaDocument
from app.graphs.models import ASTDocument, CFGDocument, DFGDocument
from app.pipeline.models import PipelineMeta, PipelineRunDocument
from app.pipeline.service import reconcile_pipeline_run
from app.purge.config import purge_settings
from app.repos.models import FileDocument, RepoDocument
from app.repos.service import cleanup_deleted_link
from app.users.models import UserRepoDocument

_BLOB_GRACE = timedelta(days=1)
"""Blobs younger than this are never swept: an uploaded zip precedes its repo row."""

_BLOB_SENTINEL_SUFFIX = ".done"
"""The worker's materialized marker, mirrored from its `reuse_materialized`."""

_BLOB_SOURCE_DEPTH = 5
"""Segments in a source root, the depth the worker's path contract relies on."""

_BLOB_SOURCE_PREFIXES = ("user/", "git/")
"""Where source lives, as minted by `analyze_file` and `_git_blob_path`."""

_LINK_CHILDREN: tuple[type[Document], ...] = (
    ChatThreadDocument,
    DeepAnalysisDocument,
)
"""Documents owned by a user's link through their `(user_id, repo_id)`."""

_RECOUNT_DELAY = timedelta(minutes=10)
"""Wait before trusting a count with no link, far longer than any join takes."""

_REPO_CHILDREN: tuple[type[Document], ...] = (
    FileDocument,
    FileDocumentationDocument,
    RepoMetaDocument,
    ASTDocument,
    CFGDocument,
    DFGDocument,
    PipelineRunDocument,
    UserRepoDocument,
)
"""Documents owned by a repository through their `repo_id`."""

_SEARCH_DELETE_BATCH = 1000
"""Chunks deleted from Azure AI Search per round trip."""

_SEARCH_FACET_COUNT = 100_000
"""Upper bound on distinct `repo_id` values read from Azure AI Search at once."""

_purge_task: asyncio.Task[None] | None = None
"""The running purge loop, set by `start_purge_loop`."""


def _blob_source_root(name: str) -> str | None:
    """Map a blob name to the source root it belongs to.

    Args:
        name(str): The blob name.

    Returns:
        str | None: The root (a repository's `blob_path`), or `None` when the
            blob is not under one.
    """
    segments = name.split("/")
    if len(segments) < _BLOB_SOURCE_DEPTH:
        return None
    root = "/".join(segments[:_BLOB_SOURCE_DEPTH])
    if len(segments) == _BLOB_SOURCE_DEPTH:
        for suffix in (".zip", _BLOB_SENTINEL_SUFFIX):
            root = root.removesuffix(suffix)
    return root


async def _delete_blob_root(
    container: ContainerClient, root: str, names: list[str], cutoff: datetime
) -> None:
    """Delete a source root's blobs unless a repository points at it again.

    Args:
        container(ContainerClient): The source blob container.
        root(str): The source root, a repository's `blob_path`.
        names(list[str]): The root's blobs older than `cutoff`.
        cutoff(datetime): Blobs modified after this are spared.
    """
    sentinel = f"{root}{_BLOB_SENTINEL_SUFFIX}"
    with suppress(ResourceNotFoundError):
        await container.delete_blob(sentinel)
    if await RepoDocument.find_one(RepoDocument.blob_path == root):
        return
    for name in names:
        if name == sentinel:
            continue
        with suppress(ResourceModifiedError, ResourceNotFoundError):
            await container.delete_blob(name, if_unmodified_since=cutoff)


async def _delete_if_expired(user_repo: UserRepoDocument, cutoff: datetime) -> bool:
    """Delete a link only if it is still expired when the delete lands.

    This conditional delete is what arbitrates a renewal racing the expiry: a
    link renewed since it was scanned no longer matches, so it is kept.

    Args:
        user_repo(UserRepoDocument): The link, as scanned.
        cutoff(datetime): The oldest clock start still within retention.

    Returns:
        bool: Whether this call deleted the link.
    """
    result = await UserRepoDocument.find_one(
        UserRepoDocument.id == user_repo.id, _expired(cutoff)
    ).delete()
    return result is not None and result.deleted_count == 1


async def _delete_repo_chunks(repo_id: str) -> None:
    """Delete every Azure AI Search chunk of a repository.

    Searches again after each batch rather than paging, since every delete
    shifts the result set underneath a page cursor.

    Args:
        repo_id(str): The repository ID, an ObjectId hex, so safe to interpolate.
    """
    client = get_vectorstore().async_client
    while True:
        results = await client.search(
            search_text="*",
            filter=f"repo_id eq '{repo_id}'",
            select=["id"],
            top=_SEARCH_DELETE_BATCH,
        )
        ids = [{"id": doc["id"]} async for doc in results]
        if not ids:
            return
        await client.delete_documents(documents=ids)


def _expired(cutoff: datetime) -> Or:
    """Match links whose retention clock started before `cutoff`.

    Args:
        cutoff(datetime): The oldest clock start still within retention.

    Returns:
        Or: The store-side filter.
    """
    return Or(
        LT(UserRepoDocument.renewed_at, cutoff),
        And(
            Eq(UserRepoDocument.renewed_at, None),
            LT(UserRepoDocument.created_at, cutoff),
        ),
    )


async def _wait_before_recount() -> None:
    """Give any join in progress the time to insert its link or roll back."""
    await asyncio.sleep(_RECOUNT_DELAY.total_seconds())


async def expire_links() -> None:
    """Delete every link past its retention, then release what it held.

    The delete is conditional on the link still being expired, so a renewal
    landing at the same moment wins and the link is kept.
    """
    if purge_settings.PURGE_LINK_EXPIRY_DAYS == 0:
        return

    cutoff = datetime.now(UTC) - timedelta(days=purge_settings.PURGE_LINK_EXPIRY_DAYS)
    expired_links = await UserRepoDocument.find(_expired(cutoff)).to_list()

    for user_repo in expired_links:
        try:
            if await _delete_if_expired(user_repo, cutoff):
                await cleanup_deleted_link(user_repo)
        except Exception:
            logger.exception(f"Purge: Failed to expire link '{user_repo.id}'.")


def link_expires_at(user_repo: UserRepoDocument) -> datetime | None:
    """Report when a link becomes eligible for expiry.

    The link is removed at the first purge run after this instant, and stays
    renewable until then.

    Args:
        user_repo(UserRepoDocument): The user's link.

    Returns:
        datetime | None: The expiry instant, or `None` when expiry is disabled.
    """
    if purge_settings.PURGE_LINK_EXPIRY_DAYS == 0:
        return None
    started_at = user_repo.renewed_at or user_repo.created_at
    return started_at + timedelta(days=purge_settings.PURGE_LINK_EXPIRY_DAYS)


async def purge() -> None:
    """Run every purge stage once, in dependency order.

    Each stage is independent and idempotent, so one failing does not stop the
    next, and whatever is left behind is collected on the next run.
    """
    logger.info("Purge: Starting.")
    stages: list[Callable[[], Awaitable[None]]] = [
        expire_links,
        repair_counts,
        purge_orphan_repos,
        sweep_mongo,
        sweep_search,
        sweep_blobs,
    ]
    for stage in stages:
        try:
            await stage()
        except Exception:
            logger.exception(f"Purge: Stage '{stage.__name__}' failed.")
    logger.info("Purge: Done.")


async def purge_orphan_repos() -> None:
    """Hard-delete every repository nobody holds.

    Only the `RepoDocument` is deleted here. The sweeps collect what it owned.
    A pipeline run is claimed first, through the in-flight partial unique index,
    so a repository is never deleted under an analysis still writing to it, and
    no analysis can start once the claim is held.
    """
    orphans = await RepoDocument.find(LTE(RepoDocument.user_count, 0)).to_list()

    for repo in orphans:
        try:
            await reconcile_pipeline_run(repo.id)  # type: ignore[arg-type]
            claim = PipelineRunDocument(
                repo_id=repo.id,
                meta=PipelineMeta(step="purge", message="Purging repository."),
            )
            try:
                await claim.insert()
            except DuplicateKeyError:
                logger.info(f"Purge: Repo '{repo.id}' has a run in flight, skipped.")
                continue
            await RepoDocument.find_one(
                RepoDocument.id == repo.id, LTE(RepoDocument.user_count, 0)
            ).delete()
        except Exception:
            logger.exception(f"Purge: Failed to purge repo '{repo.id}'.")


async def repair_counts() -> None:
    """Reset to zero the count of repositories that a crash left with no link.

    A crash between deleting a link and decrementing `user_count` leaves the
    count too high forever. Recounting on the spot would race
    `_acquire_repo_link`, which increments before it inserts the link, and could
    set the count too low, which is unrecoverable. So suspects are observed,
    left for `_RECOUNT_DELAY`, and reset only if they still have no link and
    their count has not moved: a join in progress has by then either inserted
    its link or changed the count.
    """
    candidates = await RepoDocument.find(GT(RepoDocument.user_count, 0)).to_list()
    linked = set(await UserRepoDocument.distinct("repo_id"))
    suspects = {
        repo.id: repo.user_count for repo in candidates if repo.id not in linked
    }
    if not suspects:
        return

    await _wait_before_recount()

    for repo_id, observed in suspects.items():
        try:
            if await UserRepoDocument.find_one(UserRepoDocument.repo_id == repo_id):
                continue
            await RepoDocument.find_one(
                RepoDocument.id == repo_id,
                RepoDocument.user_count == observed,
            ).update(
                Set({RepoDocument.user_count: 0})  # type: ignore[no-untyped-call]
            )
        except Exception:
            logger.exception(f"Purge: Failed to repair count of repo '{repo_id}'.")


async def run_purge_loop() -> None:
    """Run `purge` at every `PURGE_CRON` time until cancelled."""
    while True:
        now = datetime.now(UTC)
        next_run = next(CronSim(purge_settings.PURGE_CRON, now))
        await asyncio.sleep((next_run - now).total_seconds())
        await purge()


def start_purge_loop() -> None:
    """Start `run_purge_loop` in the background."""
    global _purge_task

    logger.info("Purge: Starting the purge loop...")

    _purge_task = asyncio.create_task(run_purge_loop())

    logger.info("Purge: Purge loop started.")


async def stop_purge_loop() -> None:
    """Cancel the purge loop and wait for it to finish."""
    global _purge_task

    if _purge_task is None:
        return

    logger.info("Purge: Stopping the purge loop...")

    _purge_task.cancel()
    with suppress(asyncio.CancelledError):
        await _purge_task
    _purge_task = None

    logger.info("Purge: Purge loop stopped.")


async def sweep_blobs() -> None:
    """Delete source blobs no repository points at.

    A source root is shared by every repository with the same `blob_path` (git
    clones across analyzer versions, zip relaunches), so it is only deleted once
    none is left. The order closes the race with a repository re-created on the
    same root. The worker's sentinel goes first, so any run starting afterwards
    re-materializes instead of reusing. The re-check then catches a run that
    saw the sentinel just before, whose repository already exists. Finally,
    every delete is conditional on the blob's age, sparing what a
    re-materialization has just rewritten.
    """
    container = get_container_client()
    cutoff = datetime.now(UTC) - _BLOB_GRACE
    live = set(await RepoDocument.distinct("blob_path"))

    candidates: defaultdict[str, list[str]] = defaultdict(list)
    for prefix in _BLOB_SOURCE_PREFIXES:
        async for blob in container.list_blobs(name_starts_with=prefix):
            root = _blob_source_root(blob.name)
            if root is not None and root not in live and blob.last_modified < cutoff:
                candidates[root].append(blob.name)

    for root, names in candidates.items():
        try:
            await _delete_blob_root(container, root, names, cutoff)
        except Exception:
            logger.exception(f"Purge: Failed to sweep blobs under '{root}'.")


async def sweep_mongo() -> None:
    """Delete MongoDB documents whose parent no longer exists.

    Links' children are swept before threads' children, so a thread removed
    here has its messages and checkpoints removed in the same run. Children are
    read before their parents, so a parent created mid-sweep is never taken for
    a deleted one.
    """
    for model in _REPO_CHILDREN:
        child_repo_ids = set(await model.distinct("repo_id"))
        orphan_ids = child_repo_ids - set(await RepoDocument.distinct("_id"))
        if orphan_ids:
            await model.find({"repo_id": {"$in": list(orphan_ids)}}).delete()

    for model in _LINK_CHILDREN:
        owners = {
            (doc["user_id"], doc["repo_id"])
            async for doc in model.get_pymongo_collection().find(
                {}, {"_id": 0, "user_id": 1, "repo_id": 1}
            )
        }
        links = {
            (link.user_id, link.repo_id)
            for link in await UserRepoDocument.find_all().to_list()
        }
        for user_id, repo_id in owners - links:
            await model.find({"user_id": user_id, "repo_id": repo_id}).delete()

    message_thread_ids = set(await ChatMessageDocument.distinct("thread_id"))
    orphan_threads = message_thread_ids - set(await ChatThreadDocument.distinct("_id"))
    if orphan_threads:
        await ChatMessageDocument.find(
            In(ChatMessageDocument.thread_id, orphan_threads)
        ).delete()

    database = ChatThreadDocument.get_pymongo_collection().database
    for name in (CHECKPOINT_COLLECTION_NAME, CHECKPOINT_WRITES_COLLECTION_NAME):
        collection = database[name]
        checkpoint_keys = set(await collection.distinct("thread_id"))
        thread_keys = {
            str(thread_id) for thread_id in await ChatThreadDocument.distinct("_id")
        }
        orphan_keys = checkpoint_keys - thread_keys
        if orphan_keys:
            await collection.delete_many({"thread_id": {"$in": list(orphan_keys)}})


async def sweep_search() -> None:
    """Delete Azure AI Search chunks whose repository no longer exists."""
    client = get_vectorstore().async_client
    results = await client.search(
        search_text="*",
        facets=[f"repo_id,count:{_SEARCH_FACET_COUNT}"],
        top=0,
    )
    facets = await results.get_facets() or {}
    indexed = {facet["value"] for facet in facets.get("repo_id", [])}
    live = {str(repo_id) for repo_id in await RepoDocument.distinct("_id")}

    for repo_id in indexed - live:
        try:
            await _delete_repo_chunks(repo_id)
        except Exception:
            logger.exception(f"Purge: Failed to delete chunks of repo '{repo_id}'.")
