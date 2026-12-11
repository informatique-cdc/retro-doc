"""Users service.

This module contains the business logic related to users' repository links.
"""

from beanie import PydanticObjectId

from app.auth.schemas import User
from app.users.models import UserRepoDocument


async def find_user_repo(
    user: User, repo_id: PydanticObjectId
) -> UserRepoDocument | None:
    """Find a user's link to a repository.

    Args:
        user(User): The authenticated user.
        repo_id(PydanticObjectId): The repository ID.

    Returns:
        UserRepoDocument | None: The link, or `None` if the user does not hold
            the repository.
    """
    return await UserRepoDocument.find_one(
        UserRepoDocument.user_id == user.uid,
        UserRepoDocument.repo_id == repo_id,
    )


async def get_linked_repo_ids(user: User) -> list[PydanticObjectId]:
    """List the IDs of the repositories a user is still linked to.

    Args:
        user(User): The authenticated user.

    Returns:
        list[PydanticObjectId]: The IDs of the repositories the user holds.
    """
    return await UserRepoDocument.distinct("repo_id", {"user_id": user.uid})
