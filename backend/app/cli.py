import argparse
import getpass
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, make_url, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import create_database_engine
from app.models import User
from app.routers.auth import password_hasher


def create_backup(database_url: str | URL, backup_dir: Path) -> Path:
    url = make_url(database_url) if isinstance(database_url, str) else database_url
    if url.get_backend_name() != "sqlite":
        raise ValueError("Il backup CLI supporta solo database SQLite.")
    if (
        not url.database
        or url.database == ":memory:"
        or url.database.startswith("file:")
    ):
        raise ValueError("Il backup richiede un database SQLite su file.")

    source_path = Path(url.database).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Database non trovato: {source_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = backup_dir / f"confetture-{timestamp}.db"

    with (
        closing(sqlite3.connect(source_path)) as source,
        closing(sqlite3.connect(backup_path)) as destination,
    ):
        source.backup(destination)

    return backup_path


def _alembic_config(database_url: str | URL) -> Config:
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    url = (
        database_url.render_as_string(hide_password=False)
        if isinstance(database_url, URL)
        else database_url
    )
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def migrate_database(database_url: str | URL, backup_dir: Path) -> bool:
    config = _alembic_config(database_url)
    scripts = ScriptDirectory.from_config(config)
    url = make_url(database_url) if isinstance(database_url, str) else database_url
    existing_database = bool(
        url.database
        and url.database != ":memory:"
        and not url.database.startswith("file:")
        and Path(url.database).expanduser().is_file()
    )
    migration_engine = create_database_engine(url)
    try:
        with migration_engine.connect() as connection:
            current_heads = MigrationContext.configure(connection).get_current_heads()
    finally:
        migration_engine.dispose()

    if set(current_heads) == set(scripts.get_heads()):
        return False
    if existing_database:
        create_backup(url, backup_dir)
    command.upgrade(config, "head")
    return True


def _create_admin() -> int:
    try:
        migrate_database(settings.database_url, settings.backup_dir)
        engine = create_database_engine(settings.database_url)
        try:
            with Session(engine) as db:
                if db.scalar(select(User.id).limit(1)) is not None:
                    print("Esiste già un account amministratore.", file=sys.stderr)
                    return 1

                username = input("Nome utente [admin]: ").strip() or "admin"
                if len(username) > 100:
                    print(
                        "Il nome utente non può superare 100 caratteri.",
                        file=sys.stderr,
                    )
                    return 1

                password = getpass.getpass("Password (minimo 12 caratteri): ")
                confirmation = getpass.getpass("Ripeti la password: ")
                if len(password) < 12:
                    print(
                        "La password deve contenere almeno 12 caratteri.",
                        file=sys.stderr,
                    )
                    return 1
                if password != confirmation:
                    print("Le password non coincidono.", file=sys.stderr)
                    return 1

                db.add(
                    User(
                        username=username, password_hash=password_hasher.hash(password)
                    )
                )
                db.commit()
        finally:
            engine.dispose()
    except IntegrityError:
        print("Esiste già un account con questo nome utente.", file=sys.stderr)
        return 1
    except (EOFError, OSError, SQLAlchemyError, ValueError) as error:
        print(f"Creazione amministratore non riuscita: {error}", file=sys.stderr)
        return 1

    print(f"Account amministratore '{username}' creato.")
    return 0


def _migrate() -> int:
    try:
        changed = migrate_database(settings.database_url, settings.backup_dir)
    except (OSError, SQLAlchemyError, sqlite3.Error, ValueError) as error:
        print(f"Migrazione non riuscita: {error}", file=sys.stderr)
        return 1
    print("Database aggiornato." if changed else "Database già aggiornato.")
    return 0


def _backup() -> int:
    try:
        backup_path = create_backup(settings.database_url, settings.backup_dir)
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"Backup non riuscito: {error}", file=sys.stderr)
        return 1
    print(f"Backup creato: {backup_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-admin", help="crea l'account amministratore")
    commands.add_parser("migrate", help="applica le migrazioni del database")
    commands.add_parser("backup", help="crea una copia SQLite coerente")
    args = parser.parse_args(argv)

    if args.command == "backup":
        return _backup()
    if args.command == "migrate":
        return _migrate()
    return _create_admin()


if __name__ == "__main__":
    raise SystemExit(main())
