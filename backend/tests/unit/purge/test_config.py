"""Unit tests for purge configuration."""

import pytest
from pydantic import ValidationError

from app.purge.config import PurgeSettings


class TestPurgeSettings:
    """`PurgeSettings` — validated schedule and retention."""

    def test_purge_settings_accepts_a_cron_expression(self) -> None:
        """A valid cron expression is kept as is."""
        settings = PurgeSettings(PURGE_CRON="*/5 * * * *")

        assert settings.PURGE_CRON == "*/5 * * * *"

    def test_purge_settings_rejects_an_invalid_cron_expression(self) -> None:
        """An invalid cron expression fails at startup, not at the first run."""
        with pytest.raises(ValidationError):
            PurgeSettings(PURGE_CRON="not a cron")
