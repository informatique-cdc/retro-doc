"""Purge configuration.

This module defines the purge configuration.
"""

from datetime import UTC, datetime

from cronsim import CronSim, CronSimError
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PurgeSettings(BaseSettings):
    """Purge schedule and link retention.

    `PURGE_CRON` is when the purge runs, evaluated in UTC.
    `PURGE_LINK_EXPIRY_DAYS` is how long a user's link survives without renewal.
    0 disables link expiry, while the purge of repositories nobody holds and the
    sweep still run.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PURGE_CRON: str = "0 3 * * *"
    PURGE_LINK_EXPIRY_DAYS: int = Field(default=90, ge=0)

    @field_validator("PURGE_CRON")
    @classmethod
    def _validate_cron(cls, value: str) -> str:
        """Validate a cron expression at startup rather than at first run.

        Args:
            value(str): The cron expression.

        Returns:
            str: The cron expression, unchanged.

        Raises:
            ValueError: If the expression cannot be parsed.
        """
        try:
            CronSim(value, datetime.now(UTC))
        except CronSimError as exc:
            raise ValueError(f"Invalid PURGE_CRON expression: {exc}") from exc
        return value


purge_settings = PurgeSettings()
