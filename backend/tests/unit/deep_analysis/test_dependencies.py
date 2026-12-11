"""Unit tests for deep analysis dependencies."""

import pytest
from fastapi import HTTPException

from app.auth.schemas import User
from app.deep_analysis.dependencies import get_verified_deep_analysis
from app.deep_analysis.models import DeepAnalysisDocument


class TestGetVerifiedDeepAnalysis:
    """Resolve a deep analysis the user owns, on a repository they still hold."""

    @pytest.mark.usefixtures("persisted_user_repo_doc")
    async def test_get_verified_deep_analysis_returns_when_linked(
        self, user: User, persisted_analysis: DeepAnalysisDocument
    ) -> None:
        """Returns the analysis while the user holds its repository."""
        result = await get_verified_deep_analysis(
            persisted_analysis.id,  # type: ignore[arg-type]
            user,
        )

        assert result.id == persisted_analysis.id

    async def test_get_verified_deep_analysis_raises_404_when_the_link_is_gone(
        self, user: User, persisted_analysis: DeepAnalysisDocument
    ) -> None:
        """An analysis on a repository the user no longer holds is hidden."""
        with pytest.raises(HTTPException) as exc_info:
            await get_verified_deep_analysis(
                persisted_analysis.id,  # type: ignore[arg-type]
                user,
            )

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Deep analysis not found."
