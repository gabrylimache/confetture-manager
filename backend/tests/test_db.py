from sqlalchemy import URL, text

from app.db import create_database_engine


def test_sqlite_enables_foreign_keys_and_wal(tmp_path) -> None:
    database_path = tmp_path / "nested" / "test.sqlite"
    engine = create_database_engine(URL.create("sqlite", database=str(database_path)))
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1
            assert connection.scalar(text("PRAGMA journal_mode")) == "wal"
    finally:
        engine.dispose()
