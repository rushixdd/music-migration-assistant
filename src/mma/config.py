from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


CONFIG_DIR = Path("config")
CONFIG_FILE = CONFIG_DIR / "config.yaml"


class AppConfig(BaseModel):
    library_path: str = ""
    archive_path: str = "./archive"

    database_path: str = "./data/migration.db"

    reports_path: str = "./reports"

    logs_path: str = "./logs"

    minimum_match_confidence: int = Field(default=95, ge=0, le=100)

    parallel_workers: int = 8

    enable_fingerprinting: bool = False

    dry_run: bool = True


def save_config(config: AppConfig) -> None:
    CONFIG_DIR.mkdir(exist_ok=True)

    with CONFIG_FILE.open("w", encoding="utf-8") as file:
        yaml.safe_dump(
            config.model_dump(),
            file,
            sort_keys=False,
            allow_unicode=True,
        )


def load_config() -> AppConfig:
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            "Configuration not found. Run 'music setup' first."
        )

    with CONFIG_FILE.open("r", encoding="utf-8") as file:
        data: dict[str, Any] = yaml.safe_load(file)

    return AppConfig(**data)