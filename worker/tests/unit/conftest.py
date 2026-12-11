"""Unit test configuration.

This module exposes shared fixtures for all tests.
It is automatically imported by pytest and applies to all tests in the suite.
Fake environment variables are set in pyproject.toml via pytest-env.
"""

from typing import Any

import mongomock.collection
import mongomock.database
import pytest
from beanie import PydanticObjectId, init_beanie
from loguru import logger
from mongomock_motor import AsyncMongoMockClient
from pymongo import IndexModel

from app.docs.models import FileDocumentationDocument, RepoMetaDocument
from app.graphs.models import ASTDocument, CFGDocument, DFGDocument
from app.pipeline.models import PipelineRunDocument
from app.repos.models import FileDocument, RepoDocument


@pytest.fixture(autouse=True)
async def _init_beanie(_mongomock_beanie_compat: None) -> None:
    """Initialize Beanie with an in-memory mongomock MongoDB."""
    mongo_client: AsyncMongoMockClient = AsyncMongoMockClient()  # type: ignore[type-arg]
    await init_beanie(
        database=mongo_client["test_db"],  # type: ignore[arg-type]
        document_models=[
            ASTDocument,
            CFGDocument,
            DFGDocument,
            FileDocument,
            FileDocumentationDocument,
            PipelineRunDocument,
            RepoDocument,
            RepoMetaDocument,
        ],
    )


@pytest.fixture
def _mongomock_beanie_compat(monkeypatch: pytest.MonkeyPatch) -> None:
    """Close two gaps between mongomock and the driver beanie 2.x expects.

    `list_collection_names`: `init_beanie` passes `authorizedCollections` and
    `nameOnly`, which mongomock 4.3.0 rejects with `TypeError`. Dropped them.

    `create_indexes`: mongomock drops `partialFilterExpression`, turning every
    partial unique index into a total one that rejects writes production
    accepts. Forwarded it.
    """
    original = mongomock.database.Database.list_collection_names

    def _list_collection_names(
        self: mongomock.database.Database,
        filter: dict[str, Any] | None = None,
        session: Any = None,
        **_kwargs: Any,
    ) -> list[str]:
        # mongomock is untyped, so the delegated call is seen as untyped/Any.
        return original(  # type: ignore[no-any-return, no-untyped-call]
            self, filter=filter, session=session
        )

    def _create_indexes(
        self: mongomock.collection.Collection,
        indexes: list[IndexModel],
        session: Any = None,
    ) -> list[str]:
        return [
            self.create_index(  # type: ignore[no-untyped-call]
                index.document["key"].items(),
                session=session,
                expireAfterSeconds=index.document.get("expireAfterSeconds"),
                unique=index.document.get("unique", False),
                sparse=index.document.get("sparse", False),
                name=index.document.get("name"),
                partialFilterExpression=index.document.get("partialFilterExpression"),
            )
            for index in indexes
        ]

    monkeypatch.setattr(
        mongomock.database.Database, "list_collection_names", _list_collection_names
    )
    monkeypatch.setattr(
        mongomock.collection.Collection, "create_indexes", _create_indexes
    )


@pytest.fixture(scope="session", autouse=True)
def _suppress_loguru() -> None:
    """Disable loguru output for the whole session to keep output clean."""
    logger.remove()


@pytest.fixture
def file_id() -> PydanticObjectId:
    """A fixed file ID for tests."""
    return PydanticObjectId("000000000000000000000002")


@pytest.fixture
def pipeline_run_id() -> PydanticObjectId:
    """A fixed pipeline run ID for tests."""
    return PydanticObjectId("000000000000000000000003")


@pytest.fixture
def repo_id() -> PydanticObjectId:
    """A fixed repository ID for tests."""
    return PydanticObjectId("000000000000000000000001")
