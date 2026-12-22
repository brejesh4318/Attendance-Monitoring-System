"""Write validated rows to the database (SQLite now, Postgres later: same code)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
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


def get_engine(url: str) -> Engine:
    engine = create_engine(url)
    metadata.create_all(engine)  # fine for now; switch to Alembic migrations later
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
