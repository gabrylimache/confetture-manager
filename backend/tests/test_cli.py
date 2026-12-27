import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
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
            "confetture",
            "imports",
            "songs",
            "instrument_slots",
            "musicians",
            "applications",
            "application_comments",
            "admin_preferences",
            "assignments",
            "published_snapshots",
            "undo_states",
        }
        public_index = next(
            index
            for index in inspect(engine).get_indexes("confetture")
            if index["name"] == "uq_confetture_single_public_current"
        )
        assert public_index["unique"] == 1
        assert public_index["dialect_options"]["sqlite_where"] is not None

        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO confetture (name, event_date, is_public_current) "
                    "VALUES ('Prima', '2026-09-30', 1)"
                )
            )
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO confetture (name, event_date, is_public_current) "
                    "VALUES ('Seconda', '2026-10-01', 1)"
                )
            )
    finally:
        engine.dispose()


def test_csv_provenance_migration_backfills_previously_imported_musicians(
    tmp_path,
) -> None:
    database_path = tmp_path / "existing.sqlite"
    database_url = URL.create("sqlite", database=str(database_path))
    alembic_config = Config(
        str(Path(__file__).resolve().parents[1] / "alembic.ini")
    )
    alembic_config.set_main_option(
        "sqlalchemy.url", database_url.render_as_string(hide_password=False)
    )
    command.upgrade(alembic_config, "0003")

    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO confetture (name, event_date, is_public_current) "
                    "VALUES ('Storica', '2026-09-30', 0)"
                )
            )
            confettura_id = connection.execute(
                text("SELECT id FROM confetture WHERE name = 'Storica'")
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO imports "
                    "(confettura_id, form_structure_json, structure_imported_at, "
                    "csv_filename, csv_sha256, original_csv_text, working_csv_text, "
                    "mapping_json, csv_imported_at) "
                    "VALUES (:confettura_id, '{}', '2026-09-30 12:00:00', "
                    "'responses.csv', :sha, :csv_text, "
                    ":csv_text, :mapping, '2026-09-30 12:00:00')"
                ),
                {
                    "confettura_id": confettura_id,
                    "sha": "a" * 64,
                    "csv_text": "Nome\nImportata\n",
                    "mapping": (
                        '{"columns":[{"column_index":0,"role":"name",'
                        '"header_text":"Nome","song_id":null}],'
                        '"accepted_cell_repairs":[]}'
                    ),
                },
            )
            connection.execute(
                text(
                    "INSERT INTO musicians "
                    "(confettura_id, full_name, declared_instruments_raw, admin_notes) "
                    "VALUES (:confettura_id, 'Importata', '', '')"
                ),
                {"confettura_id": confettura_id},
            )
            musician_id = connection.execute(
                text(
                    "SELECT id FROM musicians WHERE confettura_id = :confettura_id"
                ),
                {"confettura_id": confettura_id},
            ).scalar_one()

        command.upgrade(alembic_config, "head")

        with engine.connect() as connection:
            assert connection.execute(
                text(
                    "SELECT csv_import_id FROM musicians WHERE id = :musician_id"
                ),
                {"musician_id": musician_id},
            ).scalar_one() == 1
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


def test_migrations_to_head_keep_rows_linked_by_cascading_foreign_keys(
    tmp_path,
) -> None:
    # Regressione: le migrazioni batch ricreano musicians/confetture; con
    # foreign_keys=ON il DROP cancellava a cascata candidature e assegnazioni.
    database_path = tmp_path / "existing.sqlite"
    database_url = URL.create("sqlite", database=str(database_path))
    alembic_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_config.set_main_option(
        "sqlalchemy.url", database_url.render_as_string(hide_password=False)
    )
    command.upgrade(alembic_config, "0004")

    engine = create_engine(database_url)
    tables = (
        "confetture",
        "songs",
        "instrument_slots",
        "musicians",
        "applications",
        "application_comments",
        "assignments",
    )
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO confetture (id, name, event_date, is_public_current) "
                    "VALUES (1, 'Prova', '2026-01-01', 0)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO songs (id, confettura_id, title, position, "
                    "public_notes, admin_notes, almost_rule, is_hidden, "
                    "is_admin_validated) VALUES (1, 1, 'Brano', 0, '', '', "
                    "'auto', 0, 0)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO instrument_slots (id, song_id, display_name, "
                    "family, is_vocal, is_required, position, admin_notes) "
                    "VALUES (1, 1, 'Basso', 'Basso', 0, 1, 0, '')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO musicians (id, confettura_id, full_name, "
                    "declared_instruments_raw, reliability, is_organizer, "
                    "admin_notes) VALUES (1, 1, 'Anna', '', 5, 0, '')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO applications (musician_id, instrument_slot_id, "
                    "source) VALUES (1, 1, 'csv')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO application_comments (musician_id, song_id, text) "
                    "VALUES (1, 1, 'nota')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO assignments (instrument_slot_id, musician_id, "
                    "is_locked) VALUES (1, 1, 1)"
                )
            )

        command.upgrade(alembic_config, "head")

        with engine.connect() as connection:
            counts = {
                table: connection.execute(
                    text(f"SELECT COUNT(*) FROM {table}")
                ).scalar_one()
                for table in tables
            }
        assert counts == dict.fromkeys(tables, 1)
    finally:
        engine.dispose()
