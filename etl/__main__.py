"""Load downloaded EMIS reports into the database.

Run:  python -m etl downloads/                      (every .xlsx in the folder)
      python -m etl downloads/12-Student-Marked-Attendance_2026-12-21.xlsx
DB:   DATABASE_URL in .env, default sqlite:///data/emis.db
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Engine

from etl import load
from etl.parsers import marked_attendance
from etl.schemas import validate

REPORT = "marked_attendance"


def find_files(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(p.glob("*Marked-Attendance*.xlsx")) if p.is_dir() else [p]
    return files


def run_file(engine: Engine, path: Path) -> bool:
    started = datetime.now()
    run = {"report": REPORT, "source_file": str(path), "started_at": started}
    try:
        report = marked_attendance.parse(path)
        run["report_date"] = report.report_date
        schools = validate(report)
        with engine.begin() as conn:  # one transaction: all rows or none
            n = load.load_marked_attendance(conn, schools, report.last_updated)
            load.record_run(conn, **run, rows_loaded=n, status="ok", finished_at=datetime.now())
        print(f"ok      {path.name}: {n} schools for {report.report_date}")
        return True
    except Exception as e:  # record the failure, then carry on with the next file
        with engine.begin() as conn:
            load.record_run(conn, **run, status="failed", error=str(e), finished_at=datetime.now())
        print(f"FAILED  {path.name}: {e}", file=sys.stderr)
        return False


def main() -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="python -m etl", description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", help=".xlsx files or folders")
    ap.add_argument("--db-url", default=os.getenv("DATABASE_URL", "sqlite:///data/emis.db"))
    args = ap.parse_args()

    if args.db_url.startswith("sqlite:///"):
        Path(args.db_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = load.get_engine(args.db_url)

    files = find_files(args.paths)
    if not files:
        print("no matching .xlsx files found", file=sys.stderr)
        return 1
    results = [run_file(engine, f) for f in files]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
