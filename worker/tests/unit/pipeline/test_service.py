"""Unit tests for the pipeline service.

This module tests the per-file analysis, the source materialization arms and
the pipeline run updates, with blob storage, the LLM and RAG mocked and
MongoDB served by mongomock.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from beanie import PydanticObjectId

from app.core.language import Language
from app.docs.models import FileDocumentationDocument
from app.graphs.exceptions import PreparedSourceRequiredError
from app.graphs.service import GraphServices
from app.pipeline import service
from app.pipeline.models import PipelineMeta, PipelineRunDocument, PipelineStatus
from app.pipeline.service import (
    _blob_path_to_relative,
    _build_graphs,
    _document_file,
    compute_file_representations,
    compute_repo_representations,
    get_source_code_from_blob,
    persist_file_documents,
    stream_clone_repo,
    stream_extract_zip,
    update_pipeline_run,
)
from app.repos.models import FileDocument
from tests.unit.pipeline.conftest import make_stream, make_zip

_ZIP_PREFIX = "user/uid/00000000-0000-0000-0000-000000000000/src/project"
_GIT_PREFIX = "git/hash/0123456789abcdef/src/project"


@pytest.fixture
def fake_services() -> GraphServices:
    """Graph services whose preparer and builders all succeed."""
    services = GraphServices(
        preparer=MagicMock(),
        ast_parser=MagicMock(),
        cfg_builder=MagicMock(),
        dfg_builder=MagicMock(),
    )
    services.preparer.prepare.return_value = "tree"  # type: ignore[attr-defined]
    services.ast_parser.parse.return_value = {"file": "Main.java"}  # type: ignore[attr-defined]
    services.cfg_builder.build.return_value = [{"scope": "cfg"}]  # type: ignore[attr-defined]
    services.dfg_builder.build.return_value = [{"scope": "dfg"}]  # type: ignore[attr-defined]
    return services


@pytest.fixture
def mock_get_container(
    monkeypatch: pytest.MonkeyPatch, mock_container: MagicMock
) -> MagicMock:
    """Patch `get_container_client` to hand out the `mock_container`."""
    monkeypatch.setattr(service, "get_container_client", lambda: mock_container)
    return mock_container


@pytest.fixture
async def persisted_run(
    repo_id: PydanticObjectId, pipeline_run_id: PydanticObjectId
) -> PipelineRunDocument:
    """A persisted pending `PipelineRunDocument`."""
    run = PipelineRunDocument(id=pipeline_run_id, repo_id=repo_id)
    await run.insert()
    return run


class TestBlobPathToRelative:
    """`_blob_path_to_relative` — strip the 5-segment source prefix."""

    @pytest.mark.parametrize(
        "prefix",
        [
            pytest.param(_ZIP_PREFIX, id="zip-layout"),
            pytest.param(_GIT_PREFIX, id="git-layout"),
        ],
    )
    def test_strips_prefix(self, prefix: str) -> None:
        """Both layouts are 5 segments deep, so both strip the same way."""
        assert _blob_path_to_relative(f"{prefix}/pkg/Main.java") == "pkg/Main.java"


class TestBuildGraphs:
    """`_build_graphs` — build the AST, CFG and DFG of one file, failure-isolated."""

    def test_all_builders_receive_prepared_source(
        self, fake_services: GraphServices
    ) -> None:
        """Every builder runs on the prepared tree and its result is returned."""
        ast, cfgs, dfgs = _build_graphs(fake_services, "src", "Main.java", "blob")

        assert ast == {"file": "Main.java"}
        assert cfgs == [{"scope": "cfg"}]
        assert dfgs == [{"scope": "dfg"}]
        fake_services.cfg_builder.build.assert_called_once_with(  # type: ignore[attr-defined]
            "src", "Main.java", "tree"
        )

    def test_failed_preparation_still_runs_builders(
        self, fake_services: GraphServices
    ) -> None:
        """A raising preparer leaves `prepared` at `None` and is not a gate."""
        fake_services.preparer.prepare.side_effect = SyntaxError("bad")  # type: ignore[attr-defined]

        ast, _, _ = _build_graphs(fake_services, "src", "Main.java", "blob")

        assert ast == {"file": "Main.java"}
        fake_services.ast_parser.parse.assert_called_once_with(  # type: ignore[attr-defined]
            "src", "Main.java", None
        )

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(
                PreparedSourceRequiredError("no tree"), id="prepared-required"
            ),
            pytest.param(RuntimeError("boom"), id="unexpected-error"),
        ],
    )
    def test_failing_builder_is_isolated(
        self, fake_services: GraphServices, error: Exception
    ) -> None:
        """A failing builder yields `None` without stopping the others."""
        fake_services.ast_parser.parse.side_effect = error  # type: ignore[attr-defined]
        fake_services.cfg_builder.build.side_effect = error  # type: ignore[attr-defined]
        fake_services.dfg_builder.build.side_effect = error  # type: ignore[attr-defined]

        assert _build_graphs(fake_services, "src", "Main.java", "blob") == (
            None,
            None,
            None,
        )


class TestDocumentFile:
    """`_document_file` — generate and persist one file's documentation."""

    async def _run(self, repo_id: PydanticObjectId, file_id: PydanticObjectId) -> Any:
        """Document `Main.java` with no graph available."""
        return await _document_file(
            repo_id,
            file_id,
            "Main.java",
            "class Main {}",
            None,
            None,
            None,
            Language.JAVA,
            "blob",
        )

    async def test_reuses_existing_documentation(
        self,
        monkeypatch: pytest.MonkeyPatch,
        repo_id: PydanticObjectId,
        file_id: PydanticObjectId,
    ) -> None:
        """An already-persisted documentation is reused without an LLM call."""
        await FileDocumentationDocument(
            repo_id=repo_id, file_id=file_id, content="existing"
        ).insert()
        generate = AsyncMock()
        monkeypatch.setattr(service, "generate_documentation_file", generate)

        assert await self._run(repo_id, file_id) == (True, "existing")
        generate.assert_not_awaited()

    async def test_generates_and_persists(
        self,
        monkeypatch: pytest.MonkeyPatch,
        repo_id: PydanticObjectId,
        file_id: PydanticObjectId,
    ) -> None:
        """A new documentation is generated, then persisted."""
        persist = AsyncMock()
        monkeypatch.setattr(
            service, "generate_documentation_file", AsyncMock(return_value="doc")
        )
        monkeypatch.setattr(service, "persist_documentation", persist)

        assert await self._run(repo_id, file_id) == (True, "doc")
        persist.assert_awaited_once_with(repo_id, file_id, "doc")

    @pytest.mark.parametrize(
        "generate",
        [
            pytest.param(AsyncMock(return_value=""), id="empty-doc"),
            pytest.param(AsyncMock(side_effect=RuntimeError("llm")), id="llm-error"),
        ],
    )
    async def test_failure_persists_nothing(
        self,
        monkeypatch: pytest.MonkeyPatch,
        repo_id: PydanticObjectId,
        file_id: PydanticObjectId,
        generate: AsyncMock,
    ) -> None:
        """An empty or failed generation is reported as not persisted."""
        monkeypatch.setattr(service, "generate_documentation_file", generate)

        assert await self._run(repo_id, file_id) == (False, None)


class TestComputeFileRepresentations:
    """`compute_file_representations` — the full per-file analysis."""

    @pytest.fixture
    def mock_stages(
        self,
        monkeypatch: pytest.MonkeyPatch,
        file_id: PydanticObjectId,
        fake_services: GraphServices,
    ) -> dict[str, AsyncMock]:
        """Patch every I/O stage of the per-file analysis to succeed."""
        stages = {
            "persist_file": AsyncMock(return_value=file_id),
            "get_source_code_from_blob": AsyncMock(return_value="class Main {}"),
            "persist_ast": AsyncMock(return_value=True),
            "persist_scoped_graphs": AsyncMock(return_value=(1, 0)),
            "_document_file": AsyncMock(return_value=(True, "doc")),
            "index_file_documentation": AsyncMock(return_value=True),
        }
        for name, mock in stages.items():
            monkeypatch.setattr(service, name, mock)
        monkeypatch.setattr(service, "get_graph_services", lambda _lang: fake_services)
        return stages

    async def test_happy_path_persists_everything(
        self,
        mock_stages: dict[str, AsyncMock],
        repo_id: PydanticObjectId,
        file_id: PydanticObjectId,
    ) -> None:
        """Every stage succeeds and the documentation is indexed."""
        result = await compute_file_representations(
            f"{_ZIP_PREFIX}/Main.java", repo_id, Language.JAVA
        )

        assert result == {
            "file_id": str(file_id),
            "file_persisted": True,
            "ast_persisted": True,
            "cfg_persisted": 1,
            "cfg_failed": 0,
            "cfg_built": True,
            "dfg_persisted": 1,
            "dfg_failed": 0,
            "dfg_built": True,
            "doc_persisted": True,
            "rag_persisted": True,
        }
        mock_stages["persist_file"].assert_awaited_once_with(repo_id, "Main.java")
        mock_stages["index_file_documentation"].assert_awaited_once_with(
            repo_id=str(repo_id),
            file_id=str(file_id),
            file_path="Main.java",
            content="doc",
        )

    async def test_unpersisted_file_is_skipped(
        self, mock_stages: dict[str, AsyncMock], repo_id: PydanticObjectId
    ) -> None:
        """Without a `FileDocument` there is no anchor, so nothing else runs."""
        mock_stages["persist_file"].side_effect = RuntimeError("mongo")

        result = await compute_file_representations(
            f"{_ZIP_PREFIX}/Main.java", repo_id, Language.JAVA
        )

        assert result == service._skipped_file_result()
        mock_stages["get_source_code_from_blob"].assert_not_awaited()

    async def test_missing_doc_skips_indexing(
        self, mock_stages: dict[str, AsyncMock], repo_id: PydanticObjectId
    ) -> None:
        """No documentation means nothing to index for RAG."""
        mock_stages["_document_file"].return_value = (False, None)

        result = await compute_file_representations(
            f"{_ZIP_PREFIX}/Main.java", repo_id, Language.JAVA
        )

        assert result["doc_persisted"] is False
        assert result["rag_persisted"] is False
        mock_stages["index_file_documentation"].assert_not_awaited()

    async def test_unbuilt_graphs_report_no_failures(
        self,
        mock_stages: dict[str, AsyncMock],
        fake_services: GraphServices,
        repo_id: PydanticObjectId,
    ) -> None:
        """A builder that failed counts as not built, not as failed persists."""
        fake_services.cfg_builder.build.side_effect = RuntimeError("cfg")  # type: ignore[attr-defined]
        mock_stages["persist_scoped_graphs"].return_value = (0, 3)

        result = await compute_file_representations(
            f"{_ZIP_PREFIX}/Main.java", repo_id, Language.JAVA
        )

        assert result["cfg_built"] is False
        assert result["cfg_failed"] == 0
        assert result["dfg_failed"] == 3


class TestComputeRepoRepresentations:
    """`compute_repo_representations` — persist the repository meta summary."""

    async def test_persists_summary_with_stats(
        self, monkeypatch: pytest.MonkeyPatch, repo_id: PydanticObjectId
    ) -> None:
        """The stats are validated, summarized and persisted together."""
        persist = AsyncMock()
        monkeypatch.setattr(service, "persist_repo_meta", persist)

        await compute_repo_representations(
            repo_id, {"files_detected": 2, "files_by_extension": {".java": 2}}
        )

        _, content, stats = persist.await_args_list[0].args
        assert stats.files_detected == 2
        assert isinstance(content, str)
        assert content


class TestGetSourceCodeFromBlob:
    """`get_source_code_from_blob` — download and decode one blob."""

    async def test_decodes_with_replacement(
        self, mock_get_container: MagicMock
    ) -> None:
        """Bytes undefined in Windows-1252 are replaced rather than failing the file."""
        mock_get_container.download_blob.return_value = make_stream(b"ok \x81")

        assert await get_source_code_from_blob("blob") == "ok \ufffd"

    async def test_strips_utf8_byte_order_mark(
        self, mock_get_container: MagicMock
    ) -> None:
        """A leading UTF-8 BOM, added by Windows editors, is not kept in the source."""
        source = "package fr.cdc;\n\npublic class Compte {}\n"
        mock_get_container.download_blob.return_value = make_stream(
            b"\xef\xbb\xbf" + source.encode("utf-8")
        )

        assert await get_source_code_from_blob("blob") == source

    async def test_decodes_windows_1252(self, mock_get_container: MagicMock) -> None:
        """Legacy sources in Windows-1252 keep their accented characters."""
        source = "// Règle de gestion : calcul de la rémunération\n"
        mock_get_container.download_blob.return_value = make_stream(
            source.encode("cp1252")
        )

        assert await get_source_code_from_blob("blob") == source

    async def test_keeps_utf8(self, mock_get_container: MagicMock) -> None:
        """Valid UTF-8 is decoded unchanged."""
        source = 'class Paie { String libelle = "Prime d\'été"; }\n'
        mock_get_container.download_blob.return_value = make_stream(
            source.encode("utf-8")
        )

        assert await get_source_code_from_blob("blob") == source


class TestPersistFileDocuments:
    """`persist_file_documents` — catalog files without analysis."""

    async def test_catalogs_relative_paths(self, repo_id: PydanticObjectId) -> None:
        """One `FileDocument` is persisted per blob, at its relative path."""
        succeeded, failed = await persist_file_documents(
            repo_id, [f"{_ZIP_PREFIX}/README.md", f"{_ZIP_PREFIX}/docs/a.txt"]
        )

        paths = [doc.path for doc in await FileDocument.find_all().to_list()]
        assert (succeeded, failed) == (2, 0)
        assert sorted(paths) == ["README.md", "docs/a.txt"]


class TestStreamExtractZip:
    """`stream_extract_zip` — the zip materialization arm."""

    async def test_reuses_materialized_prefix(
        self,
        mock_get_container: MagicMock,
        list_blobs: Callable[[list[str]], None],
    ) -> None:
        """An extracted prefix is reused without opening the archive."""
        list_blobs([f"{_ZIP_PREFIX}/Main.java"])

        assert await stream_extract_zip(f"{_ZIP_PREFIX}.zip") == [
            f"{_ZIP_PREFIX}/Main.java"
        ]
        mock_get_container.download_blob.assert_not_awaited()

    async def test_extracts_uploads_then_marks(
        self, mock_get_container: MagicMock
    ) -> None:
        """Each zip entry is uploaded, then the prefix is marked materialized."""
        mock_get_container.download_blob.return_value = make_stream(
            make_zip({"Main.java": b"class Main {}"})
        )

        uploaded = await stream_extract_zip(f"{_ZIP_PREFIX}.zip")

        assert uploaded == [f"{_ZIP_PREFIX}/Main.java"]
        assert mock_get_container.upload_blob.await_args_list[-1].args == (
            f"{_ZIP_PREFIX}.done",
            b"",
        )


class TestStreamCloneRepo:
    """`stream_clone_repo` — the git materialization arm."""

    async def test_reuses_materialized_prefix(
        self,
        monkeypatch: pytest.MonkeyPatch,
        mock_get_container: MagicMock,
        list_blobs: Callable[[list[str]], None],
    ) -> None:
        """A cloned commit is reused without cloning again."""
        clone = AsyncMock()
        monkeypatch.setattr(service, "clone_at_commit", clone)
        list_blobs([f"{_GIT_PREFIX}/Main.java"])

        reused = await stream_clone_repo(_GIT_PREFIX, "url", "sha", None, None)

        assert reused == [f"{_GIT_PREFIX}/Main.java"]
        clone.assert_not_awaited()

    async def test_clones_uploads_then_marks(
        self, monkeypatch: pytest.MonkeyPatch, mock_get_container: MagicMock
    ) -> None:
        """The checkout is walked and uploaded, then marked materialized."""

        async def _clone(dest: Path, *_args: Any) -> str:
            dest.mkdir(parents=True)
            (dest / "Main.java").write_bytes(b"class Main {}")
            return "sha"

        monkeypatch.setattr(service, "clone_at_commit", _clone)

        uploaded = await stream_clone_repo(_GIT_PREFIX, "url", "sha", "main", "tok")

        assert uploaded == [f"{_GIT_PREFIX}/Main.java"]
        assert mock_get_container.upload_blob.await_args_list[-1].args == (
            f"{_GIT_PREFIX}.done",
            b"",
        )


class TestUpdatePipelineRun:
    """`update_pipeline_run` — patch the run status and progress."""

    async def test_running_with_meta(
        self, persisted_run: PipelineRunDocument, pipeline_run_id: PydanticObjectId
    ) -> None:
        """A progress update sets the status and the meta, but no end time."""
        await update_pipeline_run(
            pipeline_run_id,
            status=PipelineStatus.RUNNING,
            meta=PipelineMeta(message="Extracting...", step="extract"),
        )

        run = await PipelineRunDocument.get(pipeline_run_id)
        assert run is not None
        assert run.status == PipelineStatus.RUNNING
        assert run.meta == PipelineMeta(message="Extracting...", step="extract")
        assert run.finished_at is None

    async def test_completed_clears_meta(
        self, persisted_run: PipelineRunDocument, pipeline_run_id: PydanticObjectId
    ) -> None:
        """Completion records the end time and drops the progress meta."""
        await update_pipeline_run(
            pipeline_run_id, meta=PipelineMeta(message="Working...", step="analyze")
        )

        await update_pipeline_run(pipeline_run_id, status=PipelineStatus.COMPLETED)

        run = await PipelineRunDocument.get(pipeline_run_id)
        assert run is not None
        assert run.status == PipelineStatus.COMPLETED
        assert run.meta is None
        assert run.finished_at is not None
