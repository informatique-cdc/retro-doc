"""Unit tests for the graph registry.

This module tests the mapping from a language to its graph services.
"""

from unittest.mock import MagicMock

import pytest

from app.core.language import Language
from app.graphs.service import (
    JavaASTParserService,
    JavaCFGBuilderService,
    JavaDFGBuilderService,
    JavaSourcePreparerService,
    get_graph_services,
)


class TestGetGraphServices:
    """`get_graph_services` — resolve the graph services of a language."""

    def test_java_maps_to_java_services(self) -> None:
        """Java resolves to the Java preparer, parser and builders."""
        services = get_graph_services(Language.JAVA)

        assert isinstance(services.preparer, JavaSourcePreparerService)
        assert isinstance(services.ast_parser, JavaASTParserService)
        assert isinstance(services.cfg_builder, JavaCFGBuilderService)
        assert isinstance(services.dfg_builder, JavaDFGBuilderService)

    def test_unsupported_language_raises(self) -> None:
        """A language without registered services raises `ValueError`."""
        with pytest.raises(ValueError, match="Unsupported language"):
            get_graph_services(MagicMock(spec=Language))
