"""Users Object Document Models (ODM).

This module defines the ODM related to Users.
"""

from datetime import UTC, datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel


class UserRepoDocument(Document):
    """A user's link to a repository."""

    name: str
    user_id: str
    repo_id: PydanticObjectId
    color: str | None = Field(default=None, max_length=50)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    """When the link was made, which starts its retention clock."""
    renewed_at: datetime | None = None
    """When the link was last renewed, which restarts its retention clock."""

    class Settings:
        name = "user_repos"
        keep_nulls = False
        indexes = [
            IndexModel([("user_id", 1), ("repo_id", 1)], unique=True),
        ]
