"""Unit test configuration for deep analysis.

This module provides database-backed fixtures (via mongomock)
shared by several deep analysis test modules.
"""

import pytest
from beanie import PydanticObjectId

from app.auth.schemas import User
from app.deep_analysis.models import DeepAnalysisDocument


@pytest.fixture
async def persisted_analysis(
    user: User, repo_id: PydanticObjectId
) -> DeepAnalysisDocument:
    """A persisted `DeepAnalysisDocument` owned by `user` on `repo_id`."""
    return await DeepAnalysisDocument(
        user_id=user.uid,
        repo_id=repo_id,
        query="How does it work?",
    ).insert()
