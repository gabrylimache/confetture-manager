import sqlite3

from sqlalchemy import URL, create_engine, inspect, select
from sqlalchemy.orm import Session

from app.cli import create_backup, main, migrate_database
from app.config import settings
from app.models import User


def test_backup_creates_consistent_sqlite_copy(tmp_path) -> None:
    database_path = tmp_path / "source.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE sample (value TEXT)")
        connection.execute("INSERT INTO sample VALUES ('preserved')")

    backup_path = create_backup(
        URL.create("sqlite", database=str(database_path)),
        tmp_path / "backups",
    )

    with sqlite3.connect(backup_path) as connection:
        assert connection.execute("SELECT value FROM sample").fetchone() == (
            "preserved",
        )


def test_migrate_creates_schema_and_is_idempotent(tmp_path) -> None:
    database_path = tmp_path / "data" / "confetture.db"
    database_path.parent.mkdir(parents=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE legacy (value TEXT)")
        connection.execute("INSERT INTO legacy VALUES ('preserved')")
    database_url = URL.create("sqlite", database=str(database_path))
    backup_dir = tmp_path / "backups"

    assert migrate_database(database_url, backup_dir)
    backups = list(backup_dir.glob("*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("SELECT value FROM legacy").fetchone() == (
            "preserved",
        )
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name = 'alembic_version'"
            ).fetchone()
            is None
        )

    assert not migrate_database(database_url, backup_dir)
    assert len(list(backup_dir.glob("*.db"))) == 1

    engine = create_engine(database_url)
    try:
        assert set(inspect(engine).get_table_names()) >= {
            "users",
            "admin_access_logs",
            "alembic_version",
        }
    finally:
        engine.dispose()


def test_create_admin_prompts_for_password(tmp_path, monkeypatch, capsys) -> None:
    database_path = tmp_path / "data" / "confetture.db"
    monkeypatch.setattr(
        settings, "database_url", f"sqlite:///{database_path.as_posix()}"
    )
    monkeypatch.setattr(settings, "backup_dir", tmp_path / "backups")
    answers = iter(["admin"])
    passwords = iter(["correct horse battery", "correct horse battery"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(passwords))

    assert main(["create-admin"]) == 0
    assert "creato" in capsys.readouterr().out

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    try:
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.username == "admin"))
            assert user is not None
            assert user.password_hash != "correct horse battery"
    finally:
        engine.dispose()
