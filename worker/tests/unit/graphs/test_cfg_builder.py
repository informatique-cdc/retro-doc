"""Unit tests for the Java CFG builder.

This module tests the per-method control flow graphs built from a shared
`javalang` tree.
"""

from typing import Any

import pytest

from app.graphs.exceptions import PreparedSourceRequiredError
from app.graphs.service import JavaCFGBuilderService, JavaSourcePreparerService


@pytest.fixture
def cfgs(
    java_source: str, file_path: str, prepared_tree: Any
) -> dict[str, dict[str, Any]]:
    """The CFGs built from the shared Java source, by method name."""
    built = JavaCFGBuilderService().build(java_source, file_path, prepared_tree)
    return {cfg["method_name"]: cfg for cfg in built}


def _edge_labels(cfg: dict[str, Any]) -> set[str]:
    """The distinct edge labels of a CFG."""
    return {edge["label"] for edge in cfg["edges"]}


class TestBuild:
    """`build` — one CFG per method body of every class and interface."""

    def test_requires_prepared_source(self, java_source: str, file_path: str) -> None:
        """A missing prepared tree raises `PreparedSourceRequiredError`."""
        with pytest.raises(PreparedSourceRequiredError):
            JavaCFGBuilderService().build(java_source, file_path, None)

    def test_builds_one_cfg_per_method_body(
        self, cfgs: dict[str, dict[str, Any]]
    ) -> None:
        """Abstract interface methods are skipped, default ones are built."""
        assert list(cfgs) == [
            "compareTo",
            "add",
            "sum",
            "describe",
            "load",
            "iterator",
            "discounted",
        ]
        assert cfgs["compareTo"]["scope"] == (
            "method:com.example.shop.Cart#compareTo(com.example.shop.Cart):int"
        )

    def test_graphs_are_well_formed(self, cfgs: dict[str, dict[str, Any]]) -> None:
        """Each CFG has one entry and exit, consistent metrics and valid edges."""
        for cfg in cfgs.values():
            node_ids = {node["id"] for node in cfg["nodes"]}
            types = [node["type"] for node in cfg["nodes"]]

            assert types.count("entry") == 1
            assert types.count("exit") == 1
            assert cfg["metrics"]["nodes_count"] == len(cfg["nodes"])
            assert cfg["metrics"]["edges_count"] == len(cfg["edges"])
            assert all(
                edge["from"] in node_ids and edge["to"] in node_ids
                for edge in cfg["edges"]
            )

    @pytest.mark.parametrize(
        ("method", "complexity"),
        [
            pytest.param("iterator", 1, id="straight-line"),
            pytest.param("add", 2, id="single-if"),
            pytest.param("compareTo", 3, id="if-else-if"),
            pytest.param("sum", 8, id="loops-break-continue"),
        ],
    )
    def test_cyclomatic_complexity(
        self, cfgs: dict[str, dict[str, Any]], method: str, complexity: int
    ) -> None:
        """Cyclomatic complexity counts the decision points of the method."""
        assert cfgs[method]["metrics"]["cyclomatic_complexity"] == complexity

    def test_loops_add_back_edges(self, cfgs: dict[str, dict[str, Any]]) -> None:
        """Loop bodies flow back to their condition through a `loop` edge."""
        assert "loop" in _edge_labels(cfgs["sum"])

    def test_switch_adds_case_edges(self, cfgs: dict[str, dict[str, Any]]) -> None:
        """A switch branches to each case and the default."""
        labels = _edge_labels(cfgs["describe"])

        # `case 1:` is an int literal, so its label carries no quotes
        assert {"case:1", "case:2", "default"} <= labels

    def test_try_adds_exception_edges(self, cfgs: dict[str, dict[str, Any]]) -> None:
        """A try block flows to its catch handlers through `exception` edges."""
        assert "exception" in _edge_labels(cfgs["load"])

    def test_statement_nodes_have_source_ref(
        self, cfgs: dict[str, dict[str, Any]], file_path: str
    ) -> None:
        """Nodes with a known source line point back to it with a stable key."""
        located = [
            node["metadata"]
            for cfg in cfgs.values()
            for node in cfg["nodes"]
            if "source_ref" in node["metadata"]
        ]

        assert located
        for metadata in located:
            assert metadata["source_ref"]["file"] == file_path
            assert metadata["stmt_key"].startswith(f"stmt:{file_path}:")

    def test_empty_class_builds_nothing(self, file_path: str) -> None:
        """A class without methods yields no CFG."""
        source = "class Empty {}"
        tree = JavaSourcePreparerService().prepare(source, file_path)

        assert JavaCFGBuilderService().build(source, file_path, tree) == []
