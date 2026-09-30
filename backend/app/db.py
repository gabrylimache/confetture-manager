from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, URL, create_engine, event, make_url
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


def _is_memory_database(url: URL) -> bool:
    return (
        url.database is None
        or url.database == ":memory:"
        or url.query.get("mode") == "memory"
    )


def create_database_engine(database_url: str | URL) -> Engine:
    url = make_url(database_url) if isinstance(database_url, str) else database_url
    if url.get_backend_name() != "sqlite":
        raise ValueError("Questo scheletro supporta solo SQLite.")

    database = url.database
    if database and not _is_memory_database(url) and not database.startswith("file:"):
        Path(database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    connect_args = {"check_same_thread": False}
    engine_options = {"poolclass": StaticPool} if _is_memory_database(url) else {}
    engine = create_engine(url, connect_args=connect_args, **engine_options)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    if not _is_memory_database(url):

        @event.listens_for(engine, "first_connect")
        def enable_wal(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.fetchone()
            cursor.close()

    return engine


engine = create_database_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
