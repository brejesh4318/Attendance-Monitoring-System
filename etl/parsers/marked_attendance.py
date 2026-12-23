"""Parse the EMIS "Student Attendance Marked" report (.xlsx).

Every sheet has 4 rows of report info above its table (the header is on Excel row 5):
  Abstract  - district count of schools per marked status   -> used only as a cross-check
  Summary   - district count of students                    -> not needed (Detailed has it)
  Detailed  - one row per school                             -> the data we load
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

HEADER_ROW = 4  # 0-based index of the table header row (Excel row 5)

# EMIS column name -> our column name
COLUMNS = {
    "Attendance_date": "attendance_date",
    "District": "district",
    "Education District": "education_district",
    "Block": "block",
    "UDISE": "udise",
    "School Name": "school_name",
    "School Type": "school_type",
    "Category": "category",
    "Management": "management",
    "Total Section": "total_sections",
    "Working Section": "working_sections",
    "Marked Section": "marked_sections",
    "Unmarked Section": "unmarked_sections",
    "Not Applicable": "na_sections",
    "Total": "students_total",
    "Total Present": "students_present",
    "Total Absent": "students_absent",
    "Marked Status": "marked_status",
    "Working_status": "working_status",
}
TEXT_COLUMNS = [
    "district",
    "education_district",
    "block",
    "school_name",
    "school_type",
    "category",
    "management",
    "working_status",
]

MARKED_STATUS = {
    "Fully Marked Schools": "fully_marked",
    "Partially Marked Schools": "partially_marked",
    "Un Marked Schools": "unmarked",
    "Please logout and login": "logout_login",
    "Not Applicable": "not_applicable",  # school not working that day (first seen 2026-12-23)
}

ABSTRACT_COLUMNS = {
    "Total": "total",
    "Fully Marked Schools": "fully_marked",
    "Parially Marked Schools": "partially_marked",  # sic: the typo is EMIS's
    "Un Marked Schools": "unmarked",
    "Not Applicable": "not_applicable",
    "logout and login": "logout_login",
}


class ParseError(ValueError):
    """The file does not look like the report we expect."""


@dataclass
class MarkedAttendanceReport:
    """The parsed contents of one report file (output of ``parse``).

    Attributes:
        report_date: The attendance date the report covers (cell C3).
        last_updated: When EMIS last refreshed the data (cell E3).
        schools: One row per school, with the columns in ``COLUMNS.values()``
            (e.g. ``udise``, ``school_name``, ``students_present``,
            ``marked_status``).
        abstract: District-level school counts from the Abstract sheet,
            keyed by ``ABSTRACT_COLUMNS.values()`` (``total``,
            ``fully_marked``, ``partially_marked``, ``unmarked``,
            ``not_applicable``, ``logout_login``).
    """

    report_date: date
    last_updated: datetime
    schools: pd.DataFrame  # one row per school, columns = COLUMNS.values()
    abstract: dict[str, int]  # school counts from the Abstract sheet


def parse(path: str | Path) -> MarkedAttendanceReport:
    """Read one downloaded report into a clean DataFrame. No DB, no browser.

    This is the module's entry point: give it the .xlsx downloaded from EMIS
    and get back typed, renamed, validated data ready to load.

    Args:
        path: Path to the "Student Attendance Marked" .xlsx file.

    Returns:
        MarkedAttendanceReport: report date, last-updated time, the per-school
        DataFrame and the Abstract sheet's school counts.

    Raises:
        ParseError: If the Abstract/Detailed sheets or expected columns are
            missing, the report date cannot be read, a Marked Status value is
            unknown, or the rows' dates don't match the report date.
        FileNotFoundError: If ``path`` does not exist.

    Example:
        report = parse("downloads/attendance.xlsx")
        report.schools.head()
    """
    sheets = pd.read_excel(path, sheet_name=None, header=HEADER_ROW)
    missing = {"Abstract", "Detailed"} - sheets.keys()
    if missing:
        raise ParseError(f"{path}: missing sheet(s) {sorted(missing)}")

    report_date, last_updated = _read_meta(path)
    schools = _parse_detailed(sheets["Detailed"])
    abstract = _parse_abstract(sheets["Abstract"])

    dates = set(schools["attendance_date"])
    if dates and dates != {report_date}:
        raise ParseError(f"{path}: rows are dated {dates}, but the report says {report_date}")
    return MarkedAttendanceReport(report_date, last_updated, schools, abstract)


def _read_meta(path: str | Path) -> tuple[date, datetime]:
    """Read the report date and last-updated time from the header rows.

    Looks at the first 3 rows of the Detailed sheet (above the table):
    cell C3 holds the report date, cell E3 the last-updated timestamp
    in ``dd/mm/YYYY hh:mm:ss AM/PM`` format.

    Args:
        path: Path to the report .xlsx file.

    Returns:
        tuple[date, datetime]: ``(report_date, last_updated)``.

    Raises:
        ParseError: If either cell is missing or not in the expected format.
    """
    meta = pd.read_excel(path, sheet_name="Detailed", header=None, nrows=3)
    try:
        report_date = pd.to_datetime(meta.iloc[2, 2]).date()  # cell C3
        last_updated = pd.to_datetime(meta.iloc[2, 4], format="%d/%m/%Y %I:%M:%S %p")  # cell E3
    except (ValueError, TypeError, IndexError) as e:
        raise ParseError(f"{path}: cannot read the report date from rows 1-3: {e}") from e
    return report_date, last_updated.to_pydatetime()


def _parse_detailed(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the Detailed sheet into one tidy row per school.

    Steps: keep only the columns in ``COLUMNS`` and rename them to our names,
    drop fully empty rows, convert ``attendance_date`` to ``date``, store
    ``udise`` as a string ID, strip whitespace from text columns, and map
    ``marked_status`` to short codes via ``MARKED_STATUS``.

    Args:
        df: The raw Detailed sheet as read by ``pd.read_excel`` with
            ``header=HEADER_ROW`` (EMIS column names).

    Returns:
        pd.DataFrame: Cleaned table with the columns in ``COLUMNS.values()``.

    Raises:
        ParseError: If expected columns are missing or a Marked Status value
            is not in ``MARKED_STATUS``.
    """
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ParseError(f"Detailed sheet: missing columns {sorted(missing)}")

    df = df[list(COLUMNS)].rename(columns=COLUMNS).dropna(how="all").reset_index(drop=True)
    df["attendance_date"] = pd.to_datetime(df["attendance_date"]).dt.date
    df["udise"] = df["udise"].astype("int64").astype(str)  # an ID, not a number
    for col in TEXT_COLUMNS:
        df[col] = df[col].astype(str).str.strip()

    unknown = set(df["marked_status"]) - MARKED_STATUS.keys()
    if unknown:
        raise ParseError(f"Detailed sheet: unknown Marked Status {sorted(unknown)}")
    df["marked_status"] = df["marked_status"].map(MARKED_STATUS)
    return df


def _parse_abstract(df: pd.DataFrame) -> dict[str, int]:
    """Extract the district's school counts from the Abstract sheet.

    Used as a cross-check against the per-school Detailed data.

    Args:
        df: The raw Abstract sheet as read by ``pd.read_excel`` with
            ``header=HEADER_ROW``. Must contain exactly one non-empty row.

    Returns:
        dict[str, int]: Counts keyed by our names, e.g.
        ``{"total": 2500, "fully_marked": 2300, "partially_marked": 120,
        "unmarked": 60, "not_applicable": 15, "logout_login": 5}``.

    Raises:
        ParseError: If there isn't exactly one data row, or expected
            columns are missing.
    """
    df = df.dropna(how="all")
    if len(df) != 1:
        raise ParseError(f"Abstract sheet: expected 1 district row, found {len(df)}")
    missing = set(ABSTRACT_COLUMNS) - set(df.columns)
    if missing:
        raise ParseError(f"Abstract sheet: missing columns {sorted(missing)}")
    row = df.iloc[0]
    return {ours: int(row[theirs]) for theirs, ours in ABSTRACT_COLUMNS.items()}
