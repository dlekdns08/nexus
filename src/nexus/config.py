"""Central configuration."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "NEXUS_", "env_file": ".env"}

    anthropic_api_key: str = ""
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 8192
    temperature: float = 0.0

    log_level: str = "INFO"
    output_dir: Path = Path("./output")
    db_path: Path = Path(".nexus/nexus.db")

    host: str = "0.0.0.0"
    port: int = 8080

    max_concurrent_agents: int = 5
    max_retries: int = 2


settings = Settings()
