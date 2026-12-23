"""Write validated rows to the database (SQLite now, Postgres later: same code)."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from dotenv import load_dotenv
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Engine,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Connection

DEFAULT_DB_URL = "sqlite:///data/emis.db"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

# The tables below are the source of truth for Alembic: change them here, then run
#   alembic revision --autogenerate -m "what changed"   and review the generated file.
metadata = MetaData()

# Star schema: one row per school ...
dim_school = Table(
    "dim_school",
    metadata,
    Column("udise", String(11), primary_key=True),
    Column("school_name", Text, nullable=False),
    Column("district", Text, nullable=False),
    Column("education_district", Text, nullable=False),
    Column("block", Text, nullable=False),
    Column("school_type", Text, nullable=False),
    Column("category", Text, nullable=False),
    Column("management", Text, nullable=False),
    Column("last_seen", Date, nullable=False),
)

# ... and one row per school per day.
fact_attendance = Table(
    "fact_attendance",
    metadata,
    Column("attendance_date", Date, primary_key=True),
    Column("udise", String(11), primary_key=True),
    Column("total_sections", Integer, nullable=False),
    Column("working_sections", Integer, nullable=False),
    Column("marked_sections", Integer, nullable=False),
    Column("unmarked_sections", Integer, nullable=False),
    Column("na_sections", Integer, nullable=False),
    Column("students_total", Integer, nullable=False),
    Column("students_present", Integer, nullable=False),
    Column("students_absent", Integer, nullable=False),
    Column("marked_status", String(20), nullable=False),
    Column("working_status", Text, nullable=False),
    Column("source_last_updated", DateTime, nullable=False),
)

# One row per file processed, success or failure: answers "how fresh is the data?"
etl_runs = Table(
    "etl_runs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("report", String(50), nullable=False),
    Column("source_file", Text, nullable=False),
    Column("report_date", Date),
    Column("rows_loaded", Integer),
    Column("status", String(10), nullable=False),  # ok | failed
    Column("error", Text),
    Column("started_at", DateTime, nullable=False),
    Column("finished_at", DateTime, nullable=False),
)

SCHOOL_COLS = [c.name for c in dim_school.columns if c.name != "last_seen"]
FACT_COLS = [c.name for c in fact_attendance.columns if c.name != "source_last_updated"]


def database_url() -> str:
    """DATABASE_URL from the environment / .env; used by the ETL and by Alembic."""
    load_dotenv()
    return os.getenv("DATABASE_URL", DEFAULT_DB_URL)


def make_sqlite_dir(url: str) -> None:
    """SQLite creates the .db file itself, but not the folder it goes in."""
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)


def alembic_config(url: str | None = None) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    if url:
        cfg.set_main_option("sqlalchemy.url", url)
    return cfg


class SchemaOutOfDate(RuntimeError):
    pass


def get_engine(url: str) -> Engine:
    """Connect, and refuse to go on unless every migration has been applied.

    Tables are created and changed only by Alembic (`alembic upgrade head`), never here,
    so the database structure always matches the migration history.
    """
    engine = create_engine(url)
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    if current != head:
        engine.dispose()
        raise SchemaOutOfDate(
            f"database is at migration {current or '(none)'}, code expects {head}. "
            "Run:  alembic upgrade head"
        )
    return engine


def _upsert(conn: Connection, table: Table, rows: list[dict], keys: list[str]) -> None:
    """Insert rows; if the key already exists, overwrite it. Re-running a file never duplicates."""
    if not rows:
        return
    stmt: Any  # both dialects' Insert have on_conflict_do_update / excluded
    if conn.dialect.name == "postgresql":
        stmt = pg_insert(table)
    elif conn.dialect.name == "sqlite":
        stmt = sqlite_insert(table)
    else:
        raise NotImplementedError(conn.dialect.name)
    stmt = stmt.on_conflict_do_update(
        index_elements=keys,
        set_={c.name: stmt.excluded[c.name] for c in table.columns if c.name not in keys},
    )
    conn.execute(stmt, rows)


def load_marked_attendance(conn: Connection, schools: pd.DataFrame, last_updated: datetime) -> int:
    day = schools["attendance_date"].iloc[0]
    school_rows = schools[SCHOOL_COLS].assign(last_seen=day).to_dict("records")
    fact_rows = schools[FACT_COLS].assign(source_last_updated=last_updated).to_dict("records")
    _upsert(conn, dim_school, school_rows, ["udise"])
    _upsert(conn, fact_attendance, fact_rows, ["attendance_date", "udise"])
    return len(fact_rows)


def record_run(conn: Connection, **values: object) -> None:
    conn.execute(etl_runs.insert().values(**values))
