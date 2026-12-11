"""Unit tests for the Java AST parser.

This module tests the AST data extracted from a shared `javalang` tree, and the
canonical method keys and contexts the CFG and DFG builders reuse.
"""

from typing import Any

import pytest

from app.graphs.exceptions import PreparedSourceRequiredError
from app.graphs.service import JavaASTParserService

_CART = "com.example.shop.Cart"


@pytest.fixture
def ast(java_source: str, file_path: str, prepared_tree: Any) -> dict[str, Any]:
    """The AST data parsed from the shared Java source."""
    return JavaASTParserService().parse(java_source, file_path, prepared_tree)


@pytest.fixture
def cart(ast: dict[str, Any]) -> dict[str, Any]:
    """The top-level `Cart` class of the parsed AST."""
    return next(cls for cls in ast["classes"] if cls["fqn"] == _CART)


class TestParse:
    """`parse` — extract the file-level AST data."""

    def test_requires_prepared_source(self, java_source: str, file_path: str) -> None:
        """A missing prepared tree raises `PreparedSourceRequiredError`."""
        with pytest.raises(PreparedSourceRequiredError):
            JavaASTParserService().parse(java_source, file_path, None)

    def test_extracts_file_header(self, ast: dict[str, Any], file_path: str) -> None:
        """The file key, package and imports are extracted."""
        assert ast["file"] == file_path
        assert ast["key"] == f"file:{file_path}"
        assert ast["package"] == "com.example.shop"
        assert ast["imports"] == [
            {"path": "java.util.List", "static": False, "wildcard": False},
            {"path": "java.util.ArrayList", "static": False, "wildcard": False},
            {"path": "java.io", "static": False, "wildcard": True},
            {"path": "java.lang.Math.max", "static": True, "wildcard": False},
        ]

    def test_import_map_skips_wildcards(self, ast: dict[str, Any]) -> None:
        """Only single-type and static imports are mapped by simple name."""
        assert ast["import_map"] == {
            "List": "java.util.List",
            "ArrayList": "java.util.ArrayList",
            "max": "java.lang.Math.max",
        }

    def test_extracts_type_declarations(self, ast: dict[str, Any]) -> None:
        """Classes (incl. nested), interfaces and enums are extracted by FQN."""
        assert [cls["fqn"] for cls in ast["classes"]] == [
            _CART,
            "com.example.shop.Line",
        ]
        assert [itf["fqn"] for itf in ast["interfaces"]] == ["com.example.shop.Priced"]
        assert [enum["fqn"] for enum in ast["enums"]] == ["com.example.shop.Status"]

    def test_extracts_class_header(self, cart: dict[str, Any]) -> None:
        """The class key, modifiers, annotations and supertypes are extracted."""
        assert cart["key"] == f"type:{_CART}"
        assert cart["modifiers"] == ["public"]
        assert cart["annotations"] == [{"name": "Deprecated", "element": None}]
        assert cart["extends"] == "BaseCart"
        assert cart["implements"] == ["Iterable", "Comparable"]

    def test_resolves_field_types(self, cart: dict[str, Any]) -> None:
        """Field types resolve through imports, primitives and the own package."""
        fields = {field["name"]: field for field in cart["fields"]}

        assert list(fields) == ["LIMIT", "items", "total", "count", "owner"]
        assert fields["items"]["type_fqn"] == "java.util.List"
        assert fields["owner"]["type_fqn"] == "com.example.shop.Owner"
        assert fields["LIMIT"]["key"] == f"field:{_CART}#LIMIT:int"
        assert set(fields["LIMIT"]["modifiers"]) == {"private", "static", "final"}

    def test_extracts_methods(self, cart: dict[str, Any]) -> None:
        """Methods carry a canonical key, parameters, annotations and throws."""
        methods = {method["name"]: method for method in cart["methods"]}

        assert list(methods) == [
            "compareTo",
            "add",
            "sum",
            "describe",
            "load",
            "iterator",
        ]
        compare_to = methods["compareTo"]
        assert compare_to["key"] == f"method:{_CART}#compareTo({_CART}):int"
        assert compare_to["parameters"] == [
            {
                "name": "other",
                "type": "Cart<T>",
                "type_simple": "Cart<T>",
                "type_fqn": _CART,
                "varargs": False,
            }
        ]
        assert compare_to["annotations"] == [{"name": "Override", "element": None}]
        assert compare_to["throws"] == ["IllegalStateException", "IOException"]

    def test_extracts_statements_with_keys(self, cart: dict[str, Any]) -> None:
        """Every extracted statement has a kind, a source line and a stable key."""
        statements = [
            stmt for method in cart["methods"] for stmt in method["statements"]
        ]

        assert statements
        for stmt in statements:
            assert stmt["kind"]
            assert stmt["source_ref"]["line_start"] >= 1
            assert stmt["stmt_key"].startswith("stmt:")

    def test_extracts_interface_methods(self, ast: dict[str, Any]) -> None:
        """Abstract and default interface methods are both extracted."""
        priced = ast["interfaces"][0]

        assert [method["name"] for method in priced["methods"]] == [
            "price",
            "discounted",
        ]

    def test_parse_is_deterministic(
        self, java_source: str, file_path: str, prepared_tree: Any
    ) -> None:
        """Parsing the same tree twice yields the same data."""
        parser = JavaASTParserService()

        first = parser.parse(java_source, file_path, prepared_tree)
        second = parser.parse(java_source, file_path, prepared_tree)

        assert first == second


class TestExtractMethodKeys:
    """`extract_method_keys` — canonical method keys per owner, in order."""

    def test_keys_by_owner_in_declaration_order(self, prepared_tree: Any) -> None:
        """Keys are grouped by owner simple name, in declaration order."""
        keys = JavaASTParserService().extract_method_keys(prepared_tree)

        assert keys["Cart"][:4] == [
            f"method:{_CART}#compareTo({_CART}):int",
            f"method:{_CART}#add(java.lang.String,int):void",
            f"method:{_CART}#sum(int[]):int",
            f"method:{_CART}#describe(int):java.lang.String",
        ]
        assert keys["Line"] == []
        assert keys["Priced"] == [
            "method:com.example.shop.Priced#price():double",
            "method:com.example.shop.Priced#discounted(double):double",
        ]


class TestExtractMethodContexts:
    """`extract_method_contexts` — owner context for the DFG builder."""

    def test_contexts_carry_owner_fields_and_methods(self, prepared_tree: Any) -> None:
        """Each owner context has its FQN, field info and method keys."""
        contexts = JavaASTParserService().extract_method_contexts(prepared_tree)

        cart = contexts["Cart"]
        assert cart["owner_fqn"] == _CART
        assert {"LIMIT", "items", "total", "count", "owner"} <= set(cart["fields"])
        assert len(cart["methods"]) == 6
