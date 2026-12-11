"""Pipeline configuration.

This module defines the pipeline configuration.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class PipelineSettings(BaseSettings):
    # Pydantic settings configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Azure Durable Functions
    DURABLE_FUNCTIONS_BASE_URL: str
    # Entra ID scope of the worker app registration (e.g. "api://<id>/.default").
    # Unset: worker calls are sent without a token (local development).
    DURABLE_FUNCTIONS_AUTH_SCOPE: str | None = None

    # Analyzer version cache
    ANALYZER_VERSION_CACHE_TTL_S: int = 300
    ANALYZER_VERSION_FAILURE_CACHE_TTL_S: int = 30

    # Pipeline run reconciliation
    PIPELINE_RUN_RECONCILE_GRACE_PERIOD_S: int = 300


pipeline_settings = PipelineSettings()
