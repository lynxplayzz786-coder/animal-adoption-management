"""Application configuration following 12-factor environment rules."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

_WEAK_KEYS = {
    "",
    "dev",
    "secret",
    "changeme",
    "change-me",
    "change-this-to-a-long-random-secret-key",
    "dev-only-change-before-production-pawshome-2026",
}


def _normalize_database_url(raw_url: str | None) -> str:
    """Return a SQLAlchemy-compatible Postgres/MySQL URI or local SQLite fallback."""
    if not raw_url or not raw_url.strip():
        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(parents=True, exist_ok=True)
        db_path = (instance_dir / "pawshome.db").as_posix()
        return f"sqlite:///{db_path}"

    url = raw_url.strip()
    if url.startswith("mysql://"):
        url = "mysql+pymysql://" + url[len("mysql://"):]
    elif url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class BaseConfig:
    """Shared baseline settings for PawsHome."""

    APP_NAME = "PawsHome"
    APP_SUBTITLE = "Animal Adoption Management System"
    BASE_DIR = BASE_DIR
    INSTANCE_DIR = BASE_DIR / "instance"
    UPLOAD_FOLDER = str(BASE_DIR / "app" / "static" / "uploads")
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB upload ceiling

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 3600

    PETS_PER_PAGE = 9
    SHELTER_BRANCHES = [
        "Khanna Main Shelter",
        "Ludhiana Rescue Wing",
        "Jalandhar Care Center",
    ]
    VISIT_SLOTS = [
        "10:00 AM - 11:00 AM",
        "11:30 AM - 12:30 PM",
        "02:30 PM - 03:30 PM",
        "04:00 PM - 05:00 PM",
    ]
    SPECIES_CHOICES = ["Dog", "Cat", "Rabbit", "Bird", "Guinea Pig"]
    AGE_GROUPS = ["Baby", "Young", "Adult", "Senior"]
    SIZE_CHOICES = ["Small", "Medium", "Large"]
    VACCINATION_STATUSES = [
        "Fully Vaccinated",
        "Partially Vaccinated",
        "Pending",
    ]
    ANIMAL_STATUSES = ["Available", "Pending Visit", "Adopted", "Medical Care"]
    RESIDENCE_TYPES = [
        "Independent House",
        "Apartment",
        "Farmhouse",
        "Duplex / Villa",
    ]

    @classmethod
    def validate(cls, app_config: dict) -> None:
        """Hook for environment-specific invariant checks."""


class DevelopmentConfig(BaseConfig):
    """Local development configuration with SQLite fallback."""

    DEBUG = True
    ENV_NAME = "development"

    def __init__(self) -> None:
        self.SECRET_KEY = os.environ.get(
            "SECRET_KEY", "dev-only-change-before-production-pawshome-2026"
        )
        self.SQLALCHEMY_DATABASE_URI = _normalize_database_url(
            os.environ.get("DATABASE_URL")
        )
        self.SESSION_COOKIE_SECURE = _parse_bool(
            os.environ.get("SESSION_COOKIE_SECURE"), False
        )
        self.REMEMBER_COOKIE_SECURE = self.SESSION_COOKIE_SECURE
        self.SHOW_DEMO_LOGIN = _parse_bool(os.environ.get("SHOW_DEMO_LOGIN"), True)


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    DEBUG = False
    ENV_NAME = "production"
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    PREFERRED_URL_SCHEME = "https"

    def __init__(self) -> None:
        self.SECRET_KEY = os.environ.get("SECRET_KEY", "")
        self.SQLALCHEMY_DATABASE_URI = _normalize_database_url(
            os.environ.get("DATABASE_URL")
        )
        self.SHOW_DEMO_LOGIN = _parse_bool(os.environ.get("SHOW_DEMO_LOGIN"), False)

    @classmethod
    def validate(cls, app_config: dict) -> None:
        key = (app_config.get("SECRET_KEY") or "").strip()
        if not key or key.lower() in _WEAK_KEYS or len(key) < 32:
            raise RuntimeError(
                "Production mode requires a strong SECRET_KEY (>= 32 random chars)."
            )
        if app_config.get("SHOW_DEMO_LOGIN"):
            raise RuntimeError(
                "SHOW_DEMO_LOGIN must remain False in production deployments."
            )


class TestingConfig(BaseConfig):
    """Isolated configuration for automated pytest verification."""

    TESTING = True
    DEBUG = False
    ENV_NAME = "testing"
    SECRET_KEY = "pytest-isolated-testing-key-pawshome-2026-32bytes"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False
    SHOW_DEMO_LOGIN = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def resolve_config(config_name: str | None = None) -> BaseConfig:
    """Instantiate configuration object from explicit name or FLASK_ENV."""
    env = (config_name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    cls = CONFIG_MAP.get(env, DevelopmentConfig)
    return cls()
