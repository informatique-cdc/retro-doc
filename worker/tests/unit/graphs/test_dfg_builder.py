"""Unit tests for the Java DFG builder.

This module tests the per-method data flow graphs built from a shared
`javalang` tree.
"""

from typing import Any

import pytest

from app.graphs.exceptions import PreparedSourceRequiredError
from app.graphs.service import JavaDFGBuilderService


@pytest.fixture
def dfgs(
    java_source: str, file_path: str, prepared_tree: Any
) -> dict[str, dict[str, Any]]:
    """The DFGs built from the shared Java source, by method name."""
    built = JavaDFGBuilderService().build(java_source, file_path, prepared_tree)
    return {dfg["method_name"]: dfg for dfg in built}


def _variables(dfg: dict[str, Any], var_kind: str) -> set[str]:
    """The names of the variables of a kind in a DFG."""
    return {node["variable"] for node in dfg["nodes"] if node["var_kind"] == var_kind}


class TestBuild:
    """`build` — one DFG per method body of every class and interface."""

    def test_requires_prepared_source(self, java_source: str, file_path: str) -> None:
        """A missing prepared tree raises `PreparedSourceRequiredError`."""
        with pytest.raises(PreparedSourceRequiredError):
            JavaDFGBuilderService().build(java_source, file_path, None)

    def test_builds_one_dfg_per_method_body(
        self, dfgs: dict[str, dict[str, Any]]
    ) -> None:
        """Abstract interface methods are skipped, default ones are built."""
        assert list(dfgs) == [
            "compareTo",
            "add",
            "sum",
            "describe",
            "load",
            "iterator",
            "discounted",
        ]

    def test_graphs_are_well_formed(self, dfgs: dict[str, dict[str, Any]]) -> None:
        """Every edge connects existing nodes and carries a variable key."""
        for dfg in dfgs.values():
            node_ids = {node["id"] for node in dfg["nodes"]}

            for edge in dfg["edges"]:
                assert edge["from"] in node_ids
                assert edge["to"] in node_ids
                assert edge["type"] in ("def-use", "flow", "init")
                assert edge["var_key"]

    def test_classifies_variable_kinds(self, dfgs: dict[str, dict[str, Any]]) -> None:
        """Parameters and class fields are told apart."""
        add = dfgs["add"]

        assert {"item", "price"} <= _variables(add, "param")
        assert {"total", "count"} <= _variables(add, "field")

    def test_connects_defs_to_uses(self, dfgs: dict[str, dict[str, Any]]) -> None:
        """Parameter and local definitions are linked to their later uses."""
        discounted = dfgs["discounted"]
        def_use = [edge for edge in discounted["edges"] if edge["type"] == "def-use"]

        assert any(edge["var_key"].endswith(":p") for edge in def_use)
        assert any(edge["var_key"].endswith(":rate") for edge in def_use)

    def test_field_writes_are_counted(self, dfgs: dict[str, dict[str, Any]]) -> None:
        """Assignments to fields are counted as writes."""
        assert dfgs["add"]["metrics"]["writes_count"] > 0
        assert dfgs["load"]["metrics"]["writes_count"] > 0

    def test_method_without_variables_is_empty(
        self, dfgs: dict[str, dict[str, Any]]
    ) -> None:
        """A method touching no variable yields an empty graph."""
        iterator = dfgs["iterator"]

        assert iterator["nodes"] == []
        assert iterator["edges"] == []
        assert iterator["metrics"]["variables_count"] == 0
