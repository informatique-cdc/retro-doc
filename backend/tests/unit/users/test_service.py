"""Unit tests for the users service."""

from beanie import PydanticObjectId

from app.auth.schemas import User
from app.users.models import UserRepoDocument
from app.users.service import find_user_repo, get_linked_repo_ids


class TestGetLinkedRepoIds:
    """`get_linked_repo_ids` — the repositories a user still holds."""

    async def test_get_linked_repo_ids_returns_only_the_users_repos(
        self,
        user: User,
        user_alt: User,
        persisted_user_repo_doc: UserRepoDocument,
    ) -> None:
        """Another user's link is not counted."""
        await UserRepoDocument(
            name="theirs",
            user_id=user_alt.uid,
            repo_id=PydanticObjectId(),
        ).insert()

        result = await get_linked_repo_ids(user)

        assert result == [persisted_user_repo_doc.repo_id]


class TestFindUserRepo:
    """`find_user_repo` — a user's link to one repository, if any."""

    async def test_find_user_repo_returns_the_link(
        self, user: User, persisted_user_repo_doc: UserRepoDocument
    ) -> None:
        """Returns the link the user holds."""
        result = await find_user_repo(user, persisted_user_repo_doc.repo_id)

        assert result is not None
        assert result.id == persisted_user_repo_doc.id

    async def test_find_user_repo_is_none_for_another_users_link(
        self, user_alt: User, persisted_user_repo_doc: UserRepoDocument
    ) -> None:
        """Another user's link is not the caller's."""
        assert await find_user_repo(user_alt, persisted_user_repo_doc.repo_id) is None
