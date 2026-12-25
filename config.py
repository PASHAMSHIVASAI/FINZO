import os
from datetime import timedelta


BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base configuration for the FINZO Flask application."""

    SECRET_KEY = os.environ.get("FINZO_SECRET_KEY", "finzo-dev-secret-key-change-in-production")
    DATABASE_PATH = os.environ.get("FINZO_DB_PATH", os.path.join(BASE_DIR, "finzo.db"))
    DATABASE_URL = os.environ.get("DATABASE_URL")
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    JSON_SORT_KEYS = False
    WTF_CSRF_ENABLED = False


class TestConfig(Config):
    """Configuration used during automated testing."""

    TESTING = True
    DATABASE_PATH = os.path.join(BASE_DIR, "test_finzo.db")
    DATABASE_URL = None
