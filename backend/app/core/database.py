from collections.abc import Generator
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import ALLOWED_PROD_SSL_MODES, Settings, get_settings


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy models."""


def build_database_connect_args(cfg: Settings) -> dict[str, str]:
    """Return driver-level SSL connection arguments when running in production."""
    if not cfg.is_production:
        return {}
    try:
        query = urlsplit(cfg.database_url).query
        modes = [
            v.strip().lower()
            for v in parse_qs(query, keep_blank_values=True).get("sslmode", [])
            if v.strip()
        ]
    except Exception:
        modes = []
    for mode in modes:
        if mode in ALLOWED_PROD_SSL_MODES:
            return {"sslmode": mode}
    return {"sslmode": "require"}


def build_engine(cfg: Settings) -> Engine:
    """Create a SQLAlchemy engine configured for the active environment."""
    return create_engine(
        cfg.database_url,
        pool_pre_ping=True,
        pool_recycle=180,
        connect_args=build_database_connect_args(cfg),
    )


settings = get_settings()

engine = build_engine(settings)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and ensure cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
