"""Database engine, session factory and the Decimal column type."""

from collections.abc import Iterator
from decimal import Decimal

from sqlalchemy import String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

from app.config import DATABASE_URL, ensure_sqlite_dir


class Base(DeclarativeBase):
    pass


class DecimalText(TypeDecorator):
    """Money and share counts stored as exact decimal text, never float.

    SQLite has no decimal type: SQLAlchemy's Numeric would store a float there and
    totals would drift. Text round-trips exactly and works on PostgreSQL too.
    """

    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(Decimal(value))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


def _make_engine(url: str):
    if not url.startswith("sqlite"):
        return create_engine(url)
    in_memory = url == "sqlite://" or ":memory:" in url
    ensure_sqlite_dir(url)
    kwargs = {"connect_args": {"check_same_thread": False}}
    if in_memory:
        # One shared connection, so an in-memory database (used by the tests) survives.
        kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


engine = _make_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def init_db() -> None:
    from app import models  # noqa: F401  (registers the tables)

    Base.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
