"""Alembic runs this file for every command (upgrade, downgrade, revision --autogenerate).

The database URL comes from DATABASE_URL (in .env), the same setting the ETL uses, so
migrations always run against the database the ETL writes to. The table definitions come
from etl/load.py, which is what `alembic revision --autogenerate` compares the database to.
"""

from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy import create_engine, pool

from etl.load import database_url, make_sqlite_dir, metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# A URL set in code (alembic_config(url=...)) wins; otherwise use DATABASE_URL.
URL = config.get_main_option("sqlalchemy.url") or database_url()

target_metadata = metadata

# SQLite cannot ALTER most things in place; "batch" mode rebuilds the table instead.
# It is harmless on Postgres, so the same migration files work on both.
OPTIONS: dict[str, Any] = {
    "target_metadata": target_metadata,
    "render_as_batch": True,
    "compare_type": True,
}


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it."""
    context.configure(
        url=URL,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **OPTIONS,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Tests pass an open connection in; normal commands connect using DATABASE_URL.
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(connection=connection, **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()
        return

    make_sqlite_dir(URL)
    engine = create_engine(URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
