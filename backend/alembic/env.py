from logging.config import fileConfig

from alembic import context

from app.db import create_database_engine
from app import models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = models.User.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_database_engine(config.get_main_option("sqlalchemy.url"))
    try:
        with connectable.connect() as connection:
            # Le operazioni batch di SQLite ricreano le tabelle (copia, DROP,
            # RENAME). Con foreign_keys=ON il DROP applicherebbe ON DELETE
            # CASCADE e cancellerebbe le righe collegate (candidature,
            # assegnazioni...): durante le migrazioni i vincoli vanno spenti.
            # Il PRAGMA va eseguito fuori da una transazione.
            raw = connection.connection.driver_connection
            raw.execute("PRAGMA foreign_keys=OFF")
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
            violations = raw.execute("PRAGMA foreign_key_check").fetchall()
            raw.execute("PRAGMA foreign_keys=ON")
            if violations:
                raise RuntimeError(
                    f"Migrazione con riferimenti non validi: {violations[:5]}"
                )
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
