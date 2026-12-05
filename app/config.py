"""Application configuration loaded from environment variables."""

import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration for the Library Management System."""

    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
    DEBUG = os.environ.get("FLASK_DEBUG", "False").strip().lower() in ("true", "1", "yes")

    # Session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "False").strip().lower() in ("true", "1", "yes")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # CSRF protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Oracle Database 19c settings (mandatory; no fallback)
    ORACLE_USER = os.environ.get("ORACLE_USER", "").strip()
    ORACLE_PASSWORD = os.environ.get("ORACLE_PASSWORD", "")
    ORACLE_DSN = os.environ.get("ORACLE_DSN", "").strip()
    ORACLE_POOL_MIN = int(os.environ.get("ORACLE_POOL_MIN", "2"))
    ORACLE_POOL_MAX = int(os.environ.get("ORACLE_POOL_MAX", "10"))

    # Library policy settings
    FINE_PER_DAY = float(os.environ.get("FINE_PER_DAY", "10"))
    FINE_GRACE_DAYS = int(os.environ.get("FINE_GRACE_DAYS", "0"))
    DEFAULT_BORROW_DAYS = int(os.environ.get("DEFAULT_BORROW_DAYS", "14"))
    BOOKS_PER_PAGE = 12
    ADMIN_ITEMS_PER_PAGE = 15
