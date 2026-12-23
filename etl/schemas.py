"""Checks that run after parsing and before loading. A failed check stops the load."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

from etl.parsers.marked_attendance import COLUMNS, MARKED_STATUS, MarkedAttendanceReport


def _count() -> Column:
    return Column(int, Check.ge(0))


def _text() -> Column:
    return Column(str, Check.str_length(min_value=1))


schools_schema = DataFrameSchema(
    {
        "attendance_date": Column(object),
        "district": _text(),
        "education_district": _text(),
        "block": _text(),
        "udise": Column(str, Check.str_matches(r"^\d{11}$"), unique=True),
        "school_name": _text(),
        "school_type": _text(),
        "category": _text(),
        "management": _text(),
        "total_sections": _count(),
        "working_sections": _count(),
        "marked_sections": _count(),
        "unmarked_sections": _count(),
        "na_sections": _count(),
        "students_total": _count(),
        "students_present": _count(),
        "students_absent": _count(),
        "marked_status": Column(str, Check.isin(list(MARKED_STATUS.values()))),
        "working_status": _text(),
    },
    checks=[
        Check(
            lambda d: d.students_present + d.students_absent == d.students_total,
            error="present + absent must equal total",
        ),
        Check(
            # Not *working* sections: a closed school has 0 working sections, and all of
            # its sections are "not applicable" (seen on 2026-12-23).
            lambda d: d.marked_sections + d.unmarked_sections + d.na_sections == d.total_sections,
            error="marked + unmarked + not applicable sections must equal total sections",
        ),
        Check(
            lambda d: d.working_sections <= d.total_sections,
            error="working sections cannot exceed total sections",
        ),
    ],
    strict=True,  # fail if EMIS adds or renames a column
    ordered=False,
)
assert set(schools_schema.columns) == set(COLUMNS.values())


class ValidationError(ValueError):
    pass


def validate(report: MarkedAttendanceReport) -> pd.DataFrame:
    """Check the rows, then check they add up to the Abstract sheet's totals."""
    try:
        schools = schools_schema.validate(report.schools, lazy=True)  # lazy = list every error
    except pa.errors.SchemaErrors as e:
        raise ValidationError(f"{report.report_date}: {_describe(e.failure_cases)}") from e

    counts = schools["marked_status"].value_counts()
    expected = {"total": len(schools)} | {s: int(counts.get(s, 0)) for s in MARKED_STATUS.values()}
    wrong = {k: (v, report.abstract[k]) for k, v in expected.items() if report.abstract[k] != v}
    if wrong:
        raise ValidationError(
            f"{report.report_date}: Detailed rows do not match the Abstract sheet "
            f"(ours, theirs): {wrong}"
        )
    return schools


def _describe(failures: pd.DataFrame) -> str:
    """One line per failed check, e.g. 'present + absent must equal total: rows [0, 7]'."""
    lines = ["schema check failed:"]
    # Row-level checks report every column of a bad row, so name those by check alone.
    is_row_check = failures["schema_context"] == "DataFrameSchema"
    failures = failures.assign(where=failures["column"].where(~is_row_check, "row check"))
    for (where, check), group in failures.groupby(["where", "check"], dropna=False):
        rows = sorted(group["index"].dropna().astype(int).unique().tolist())
        more = " ..." if len(rows) > 10 else ""
        lines.append(f"  - {check} ({where}): rows {rows[:10]}{more}")
    return "\n".join(lines)
