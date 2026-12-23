"""Tests for the marked-attendance ETL, on a small FAKE workbook with EMIS's layout.

Real EMIS files stay out of git (downloads/ is ignored), so we build one here.
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, func, select

from etl import load
from etl.parsers.marked_attendance import ParseError, parse
from etl.schemas import ValidationError, validate

DAY = "2026-12-21"


def school(udise: str, status: str = "Fully Marked Schools", present: int = 9, absent: int = 1):
    closed = status == "Not Applicable"  # school not working that day: every section is N/A
    return {
        "Attendance_date": pd.Timestamp(DAY),
        "District": "FAKE DISTRICT",
        "Education District": "FAKE (DEE)",
        "Block": "Block A",
        "UDISE": int(udise),
        "School Name": f"TEST SCHOOL {udise[-2:]}",
        "School Type": "Government",
        "Category": "Primary School",
        "Management": "Test Management",
        "Total Section": 2,
        "Working Section": 0 if closed else 2,
        "Marked Section": 0 if status in ("Un Marked Schools", "Not Applicable") else 2,
        "Unmarked Section": 2 if status == "Un Marked Schools" else 0,
        "Not Applicable": 2 if closed else 0,
        "Total": present + absent,
        "Total Present": present,
        "Total Absent": absent,
        "Marked Status": status,
        "Working_status": "Fully Not Working" if closed else "Fully Working",
    }


def write_report(path: Path, schools: list[dict], abstract: dict | None = None) -> Path:
    """Write a workbook laid out like the EMIS download: 4 info rows, header on row 5."""
    detailed = pd.DataFrame(schools)
    counts = detailed["Marked Status"].value_counts()
    abstract = abstract or {
        "District": "FAKE DISTRICT",
        "Total": len(detailed),
        "Fully Marked Schools": counts.get("Fully Marked Schools", 0),
        "Parially Marked Schools": counts.get("Partially Marked Schools", 0),
        "Un Marked Schools": counts.get("Un Marked Schools", 0),
        "Not Applicable": counts.get("Not Applicable", 0),
        "logout and login": counts.get("Please logout and login", 0),
    }
    info = pd.DataFrame(
        [
            ["TN EMIS", None, None, None, None],
            ["Report ID:", "Report Name:", "Attendance Date:", None, "Report Last updated on:"],
            [None, "Fake Report", DAY, None, "21/12/2026 10:35:34 PM"],
        ]
    )
    with pd.ExcelWriter(path) as xl:
        for name, table in [("Abstract", pd.DataFrame([abstract])), ("Detailed", detailed)]:
            info.to_excel(xl, sheet_name=name, header=False, index=False)
            table.to_excel(xl, sheet_name=name, startrow=4, index=False)
    return path


@pytest.fixture
def migrated_db_url(tmp_path):
    """A fresh SQLite file with every Alembic migration applied."""
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    command.upgrade(load.alembic_config(url), "head")
    return url


@pytest.fixture
def report_file(tmp_path):
    return write_report(
        tmp_path / "report.xlsx",
        [
            school("33110100001"),
            school("33110100002", "Partially Marked Schools"),
            school("33110100003", "Un Marked Schools", present=0, absent=0),
        ],
    )


def test_parse_reads_header_dates_and_rows(report_file):
    report = parse(report_file)
    assert report.report_date == date(2026, 12, 21)
    assert report.last_updated.hour == 22
    assert len(report.schools) == 3
    assert report.schools["udise"].tolist()[0] == "33110100001"
    assert set(report.schools["marked_status"]) == {"fully_marked", "partially_marked", "unmarked"}
    assert report.abstract["partially_marked"] == 1


def test_valid_report_passes_validation(report_file):
    assert len(validate(parse(report_file))) == 3


def test_numbers_that_do_not_add_up_are_rejected(tmp_path):
    bad = school("33110100001")
    bad["Total"] = 999  # present + absent != total
    with pytest.raises(ValidationError, match="present \\+ absent"):
        validate(parse(write_report(tmp_path / "bad.xlsx", [bad])))


def test_mismatch_with_abstract_sheet_is_rejected(tmp_path):
    abstract = {
        "District": "X",
        "Total": 5,
        "Fully Marked Schools": 5,
        "Parially Marked Schools": 0,
        "Un Marked Schools": 0,
        "Not Applicable": 0,
        "logout and login": 0,
    }
    path = write_report(tmp_path / "r.xlsx", [school("33110100001")], abstract)
    with pytest.raises(ValidationError, match="Abstract"):
        validate(parse(path))


def test_closed_school_is_accepted(tmp_path):
    """A 'Not Applicable' school has 0 working sections and every section N/A (2026-12-23)."""
    path = write_report(
        tmp_path / "r.xlsx",
        [
            school("33110100001", "Un Marked Schools", 0, 0),
            school("33110100002", "Not Applicable", 0, 0),
        ],
    )
    schools = validate(parse(path))
    assert schools["marked_status"].tolist() == ["unmarked", "not_applicable"]


def test_unknown_status_is_rejected(tmp_path):
    path = write_report(tmp_path / "r.xlsx", [school("33110100001", "Something New")])
    with pytest.raises(ParseError, match="unknown Marked Status"):
        parse(path)


def test_loading_twice_does_not_duplicate(report_file, migrated_db_url):
    engine = load.get_engine(migrated_db_url)
    report = parse(report_file)
    schools = validate(report)
    for _ in range(2):
        with engine.begin() as conn:
            load.load_marked_attendance(conn, schools, report.last_updated)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(load.fact_attendance)) == 3
        assert conn.scalar(select(func.count()).select_from(load.dim_school)) == 3


def test_migrations_match_the_tables_in_load_py(migrated_db_url):
    """Fails if a table in etl/load.py was changed without writing a migration."""
    with create_engine(migrated_db_url).connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), load.metadata)
    assert diff == [], (
        f"etl/load.py and the migrations differ: {diff}\n"
        'Run:  alembic revision --autogenerate -m "describe the change"'
    )


def test_migrations_can_be_undone(migrated_db_url):
    command.downgrade(load.alembic_config(migrated_db_url), "base")
    command.upgrade(load.alembic_config(migrated_db_url), "head")


def test_etl_refuses_a_database_that_is_not_migrated(tmp_path):
    with pytest.raises(load.SchemaOutOfDate, match="alembic upgrade head"):
        load.get_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")


REAL_FILES = sorted(Path("downloads").glob("*Marked-Attendance*.xlsx"))


@pytest.mark.skipif(not REAL_FILES, reason="no downloaded EMIS files")
@pytest.mark.parametrize("path", REAL_FILES, ids=lambda p: p.name)
def test_real_downloads_parse_and_validate(path):
    validate(parse(path))
