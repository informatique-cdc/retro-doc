"""Unit tests for `app.deep_analysis.service`."""

from types import SimpleNamespace
from typing import Any

import pytest
from beanie import PydanticObjectId
from langchain_core.messages import AIMessage, HumanMessage

from app.auth.schemas import User
from app.deep_analysis.models import DeepAnalysisDocument
from app.deep_analysis.service import (
    _extract_report,
    _is_model_call_start,
    get_user_analyses,
)


class TestIsModelCallStart:
    """Recognise the event that starts an AI model call."""

    def test_ai_message_start(self) -> None:
        """An AI `message-start` payload counts as a model call."""
        assert _is_model_call_start(({"event": "message-start", "role": "ai"}, {}))

    @pytest.mark.parametrize(
        "data",
        [
            ({"event": "message-finish", "role": "ai"}, {}),
            ({"event": "message-start", "role": "human"}, {}),
            (),
            None,
            ("not-a-dict", {}),
        ],
    )
    def test_other_data(self, data: Any) -> None:
        """Anything other than an AI `message-start` payload does not count."""
        assert not _is_model_call_start(data)


class TestExtractReport:
    """Extract the report from the agent's final state."""

    def test_no_state_raises(self) -> None:
        """A run that produced no state has no report."""
        with pytest.raises(RuntimeError):
            _extract_report(None)

    def test_structured_response(self) -> None:
        """The structured response's report wins over messages."""
        result = {
            "structured_response": SimpleNamespace(report="Structured."),
            "messages": [AIMessage(content="Fallback.")],
        }

        assert _extract_report(result) == "Structured."

    def test_falls_back_to_last_ai_message(self) -> None:
        """Without a structured response, the last non-empty AI message is used."""
        result = {
            "messages": [
                AIMessage(content="First."),
                AIMessage(content="Last."),
                AIMessage(content=""),
                HumanMessage(content="Question."),
            ]
        }

        assert _extract_report(result) == "Last."

    def test_no_usable_message_raises(self) -> None:
        """A state without any non-empty AI message has no report."""
        with pytest.raises(RuntimeError):
            _extract_report({"messages": [HumanMessage(content="Question.")]})


class TestGetUserAnalyses:
    """`get_user_analyses` — the user's analyses on repositories they still hold."""

    @pytest.mark.usefixtures("persisted_user_repo_doc")
    async def test_get_user_analyses_hides_analyses_of_unlinked_repos(
        self, user: User, persisted_analysis: DeepAnalysisDocument
    ) -> None:
        """An analysis on a repository the user no longer holds is not listed."""
        await DeepAnalysisDocument(
            user_id=user.uid,
            repo_id=PydanticObjectId(),
            query="unlinked",
        ).insert()

        result = await get_user_analyses(user)

        assert [analysis.id for analysis in result] == [persisted_analysis.id]
