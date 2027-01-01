import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

_DEV_SECRET = "dev-secret-key-change-in-production"
_DEV_JWT_SECRET = "dev-jwt-secret-key-change-in-production"


def _parse_cors_origins(raw: str) -> list[str]:
    origins = [o.strip() for o in (raw or "").split(",") if o.strip() and o.strip() != "*"]
    return origins or ["http://localhost:5173", "https://localhost", "http://localhost", "capacitor://localhost"]


class Config:
    FLASK_ENV = os.getenv("FLASK_ENV", "development").lower()
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    SECRET_KEY = os.getenv("SECRET_KEY", _DEV_SECRET)
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", _DEV_JWT_SECRET)

    if FLASK_ENV == "production" and not DEBUG:
        if not SECRET_KEY or SECRET_KEY.startswith("dev-secret-key"):
            raise RuntimeError("SECRET_KEY must be set to a strong value in production.")
        if not JWT_SECRET_KEY or JWT_SECRET_KEY.startswith("dev-jwt-secret-key"):
            raise RuntimeError("JWT_SECRET_KEY must be set to a strong value in production.")

    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        hours=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_HOURS", 720))
    )

    # Handle postgres:// to postgresql+psycopg:// for compatibility with SQLAlchemy 2.0 & psycopg 3
    database_url = os.getenv("DATABASE_URL", "sqlite:///expense_tracker.db")
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif database_url.startswith("postgresql://") and not database_url.startswith("postgresql+"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

    SQLALCHEMY_DATABASE_URI = database_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    } if "sqlite" not in database_url else {}

    CORS_ORIGIN = _parse_cors_origins(os.getenv("CORS_ORIGIN", "http://localhost:5173"))
    PORT = int(os.getenv("PORT", 5000))
