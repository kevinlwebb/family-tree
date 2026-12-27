"""Application configuration classes."""

from __future__ import annotations

import os
from pathlib import Path


def _normalize_database_url(url: str | None) -> str | None:
    if not url:
        return None
    # Compatibility with platforms that emit legacy postgres:// URLs.
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


class BaseConfig:
    """Shared defaults for all environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Upload settings
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
    MAX_IMAGE_DIMENSION = 1600

    # Auto-create SQLite tables on startup for zero-config template UX.
    AUTO_CREATE_DB = True


class DevelopmentConfig(BaseConfig):
    """Local development defaults."""

    DEBUG = True


class TestingConfig(BaseConfig):
    """Isolated testing configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    AUTO_CREATE_DB = True


class ProductionConfig(BaseConfig):
    """Production defaults (expecting env-provided SECRET_KEY and DATABASE_URL)."""

    DEBUG = False
    AUTO_CREATE_DB = False


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def resolve_database_uri(instance_path: str | Path, configured_uri: str | None = None) -> str:
    """Return the SQLAlchemy database URI, defaulting to a local SQLite DB."""
    if configured_uri:
        return configured_uri
    env_uri = _normalize_database_url(os.getenv("DATABASE_URL"))
    if env_uri:
        return env_uri
    db_file = Path(instance_path) / "family_tree.db"
    return f"sqlite:///{db_file}"
