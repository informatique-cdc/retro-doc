"""Unit tests for the Java source preparer.

This module tests that the preparer parses a Java source once into the
`javalang` tree the Java graph services share.
"""

import javalang
import pytest

from app.graphs.service import JavaSourcePreparerService


class TestJavaSourcePreparer:
    """`prepare` — parse a Java source into a `javalang` compilation unit."""

    def test_returns_compilation_unit(self, java_source: str, file_path: str) -> None:
        """A valid source is parsed into a `CompilationUnit`."""
        tree = JavaSourcePreparerService().prepare(java_source, file_path)

        assert isinstance(tree, javalang.tree.CompilationUnit)
        assert tree.package.name == "com.example.shop"

    def test_invalid_source_raises(self, file_path: str) -> None:
        """A syntax error propagates so the pipeline leaves `prepared` at `None`."""
        with pytest.raises(javalang.parser.JavaSyntaxError):
            JavaSourcePreparerService().prepare("class {", file_path)
