"""Unit tests for the pipeline orchestrators.

This module drives the `analyze` orchestrator generator with a mocked durable
context, feeding each activity result back in as the runtime would.
"""

import json
from collections.abc import Generator
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.pipeline import orchestrators
from app.pipeline.schemas import FileResult

_analyze = orchestrators.analyze.build().get_user_function().orchestrator_function

_PREFIX = "user/uid/00000000-0000-0000-0000-000000000000/src/project"

_PAYLOAD: dict[str, Any] = {
    "source": "zip",
    "blob_path": f"{_PREFIX}.zip",
    "languages": [],
    "repo_id": "000000000000000000000001",
    "instance_id": "000000000000000000000003",
}


def _file_result(**overrides: Any) -> FileResult:
    """A `FileResult` for a fully analyzed file, with `overrides` applied."""
    result = FileResult(
        file_id="f",
        file_persisted=True,
        ast_persisted=True,
        cfg_persisted=2,
        cfg_failed=0,
        cfg_built=True,
        dfg_persisted=2,
        dfg_failed=0,
        dfg_built=True,
        doc_persisted=True,
        rag_persisted=True,
    )
    result.update(overrides)  # type: ignore[typeddict-item]
    return result


@pytest.fixture
def context() -> MagicMock:
    """A durable context whose calls return a tag naming the activity."""
    ctx = MagicMock()
    ctx.call_activity_with_retry.side_effect = lambda name, _retry, data: (
        name,
        json.loads(data),
    )
    ctx.task_all.side_effect = lambda tasks: ("task_all", tasks)
    return ctx


def _start(context: MagicMock, **payload: Any) -> Generator[Any, Any, Any]:
    """Start the orchestrator on `_PAYLOAD` with `payload` overrides."""
    context.get_input.return_value = {**_PAYLOAD, **payload}
    gen: Generator[Any, Any, Any] = _analyze(context)
    return gen


def _finish(gen: Generator[Any, Any, Any], value: Any) -> Any:
    """Send the last activity result and return the orchestration output."""
    with pytest.raises(StopIteration) as stop:
        gen.send(value)
    return stop.value.value


class TestAnalyze:
    """`analyze` — coordinate materialization, analysis and the summary."""

    def test_zip_run_partitions_and_summarizes(self, context: MagicMock) -> None:
        """Java files are analyzed, the rest cataloged, then stats summarized."""
        gen = _start(context)

        assert next(gen)[0] == "stamp_analyzer_version"
        name, data = gen.send(None)
        assert (name, data) == (
            "extract_zip",
            {"blob_path": f"{_PREFIX}.zip", "pipeline_run_id": _PAYLOAD["instance_id"]},
        )

        tag, catalog_tasks = gen.send(
            [f"{_PREFIX}/Main.java", f"{_PREFIX}/README.md", f"{_PREFIX}/Makefile"]
        )
        assert tag == "task_all"
        assert [task[1]["blob_paths"] for task in catalog_tasks] == [
            [f"{_PREFIX}/README.md", f"{_PREFIX}/Makefile"]
        ]

        tag, analyze_tasks = gen.send([{"file_success": 2, "file_failed": 0}])
        assert analyze_tasks == [
            (
                "process_file_batch",
                {
                    "repo_id": _PAYLOAD["repo_id"],
                    "language": "java",
                    "blob_paths": [f"{_PREFIX}/Main.java"],
                },
            )
        ]

        name, holistic = gen.send([[_file_result(rag_persisted=False)]])
        assert name == "process_holistic_analysis"

        stats = _finish(gen, None)
        assert holistic == {
            "repo_id": _PAYLOAD["repo_id"],
            "pipeline_run_id": _PAYLOAD["instance_id"],
            **stats,
        }
        assert stats["files_detected"] == 3
        assert stats["files_by_extension"] == {"(none)": 1, ".java": 1, ".md": 1}
        assert stats["file_success"] == 3
        assert stats["cfg_success"] == 2
        assert (stats["rag_success"], stats["rag_failed"]) == (0, 1)

    def test_git_run_clones_the_pinned_commit(self, context: MagicMock) -> None:
        """A git source materializes through `clone_repo` with the pinned commit."""
        gen = _start(
            context, source="git", repo_url="https://x/r.git", commit="sha", ref="main"
        )
        next(gen)

        name, data = gen.send(None)

        assert name == "clone_repo"
        assert data["repo_url"] == "https://x/r.git"
        assert (data["commit"], data["ref"], data["token"]) == ("sha", "main", None)

    def test_untargeted_language_is_only_cataloged(self, context: MagicMock) -> None:
        """With a language filter, other supported files are only cataloged."""
        gen = _start(context, languages=["python"])
        next(gen)
        gen.send(None)

        tag, catalog_tasks = gen.send([f"{_PREFIX}/Main.java"])

        assert tag == "task_all"
        assert catalog_tasks[0][0] == "persist_file_docs"
        name, _ = gen.send([{"file_success": 1, "file_failed": 0}])
        assert name == "process_holistic_analysis"

    def test_empty_catalog_fails_the_run(self, context: MagicMock) -> None:
        """Detected files with none persisted mark the run failed and raise."""
        gen = _start(context)
        next(gen)
        gen.send(None)
        gen.send([f"{_PREFIX}/README.md"])

        name, data = gen.send([{"file_success": 0, "file_failed": 1}])

        assert (name, data["status"]) == ("patch_pipeline_run", "failed")
        with pytest.raises(RuntimeError, match="no FileDocument persisted"):
            gen.send(None)
