import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _bool_env(name: str, default: str = "false") -> bool:
    return os.environ.get(name, default).lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")

    # Kubernetes value should be:
    # postgresql+psycopg2://rbac_app:LabPass123@10.10.20.10:5432/rbac_lab
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'app.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": int(os.environ.get("SQLALCHEMY_POOL_RECYCLE", "280")),
    }

    AUTO_CREATE_TABLES = _bool_env("AUTO_CREATE_TABLES", "false")

    # Converted Kubernetes version defaults to database-backed honeypot logging.
    HONEYPOT_LOG_BACKEND = os.environ.get("HONEYPOT_LOG_BACKEND", "database").lower()
    HONEYPOT_LOG_DIR = os.environ.get(
        "HONEYPOT_LOG_DIR", str(BASE_DIR / "instance" / "honeypot_logs")
    )
    HONEYPOT_RESPONSE_DELAY_SECONDS = float(
        os.environ.get("HONEYPOT_RESPONSE_DELAY_SECONDS", "0.25")
    )

    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@example.com")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

    CLEANUP_FINISHED_GAMES_DAYS = int(os.environ.get("CLEANUP_FINISHED_GAMES_DAYS", "30"))
    CLEANUP_HONEYPOT_RAW_PASSWORD_HOURS = int(
        os.environ.get("CLEANUP_HONEYPOT_RAW_PASSWORD_HOURS", "24")
    )
    CLEANUP_HONEYPOT_ATTEMPTS_DAYS = int(
        os.environ.get("CLEANUP_HONEYPOT_ATTEMPTS_DAYS", "90")
    )
