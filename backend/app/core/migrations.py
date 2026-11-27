"""Helpers for running Alembic programmatically."""
from __future__ import annotations

from pathlib import Path

from alembic.config import Config

from app.core.config import settings


def prepare_config(base_dir: Path) -> Config:
    config = Config(str(base_dir / "alembic.ini"))
    config.set_main_option("script_location", str(base_dir / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{settings.sqlite_abs}")
    return config
