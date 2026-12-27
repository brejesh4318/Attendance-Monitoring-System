"""Log in to EMIS, download the General Attendance report and load it into the database.

Run:  python -m scraper
DB:   DATABASE_URL in .env; create or update the tables first with:  alembic upgrade head
A failed download is retried (3 tries in all), except when the login itself fails. If every
try fails, the reason is saved in the etl_runs table.
With HEADLESS=false the browser stays open afterwards (close it or press Ctrl+C to finish).
"""

import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from etl import load
from etl.__main__ import REPORT, run_file
from scraper import settings
from scraper.pages.attendance_page import AttendancePage
from scraper.pages.login_page import LoginPage

RETRY_WAITS = (30, 120)  # seconds to wait before the 2nd and 3rd tries


class DownloadFailed(RuntimeError):
    """A download step failed. ``retry`` says whether trying again is safe."""

    def __init__(self, message: str, retry: bool = True):
        super().__init__(message)
        self.retry = retry


def _reason(e: Exception) -> str:
    """Return the error type and first line only.

    The rest of a Playwright error is a call log, which can contain the typed password.
    """
    return f"{type(e).__name__}: {str(e).strip().partition(chr(10))[0]}"


def download_report(page: Page) -> Path:
    """Log in to EMIS and download the General Attendance report.

    Args:
        page: An open Playwright ``Page``.

    Returns:
        Path: Location of the saved Excel file in ``downloads/``.

    Raises:
        DownloadFailed: If any step fails. The message names the step and the page
            it was on. ``retry`` is False for the login step, because repeating a
            wrong password could lock the account.
    """
    login = LoginPage(page)
    attendance = AttendancePage(page)
    steps: list[tuple[str, Callable[[], Any]]] = [
        ("open login page", login.open),
        ("log in", login.login),
        ("open reports page", attendance.open_reports),
        ("select Other Reports", attendance.select_other_reports),
        ("click Other Reports", attendance.click_other_reports),
        ("select General Attendance", attendance.select_general_attendance),
        ("download Excel", attendance.download_excel),
    ]
    result = None
    for name, action in steps:
        try:
            result = action()
        except Exception as e:
            url = page.url.partition("?")[0]  # a query string could hold a session token
            raise DownloadFailed(
                f"step '{name}' failed on {url}: {_reason(e)}", retry=action != login.login
            ) from None
        print("Done:", name)
    assert isinstance(result, Path)  # the last step returns the saved file
    print("Downloaded:", result)
    return result


def download_with_retries(p: Playwright) -> tuple[Browser, Page, Path]:
    """Download the report, starting again in a fresh browser after a failure.

    Args:
        p: A running Playwright instance.

    Returns:
        tuple: The still-open browser and page, and the path of the saved file.

    Raises:
        DownloadFailed: If the login fails, or every try fails.
    """
    tries = len(RETRY_WAITS) + 1
    for attempt in range(1, tries + 1):
        browser = None
        try:
            browser = p.chromium.launch(headless=settings.HEADLESS, slow_mo=settings.SLOW_MO)
            page = browser.new_page(no_viewport=True)
            return browser, page, download_report(page)
        except Exception as e:
            if browser:
                browser.close()
            failure = e if isinstance(e, DownloadFailed) else DownloadFailed(_reason(e))
            print(
                f"{datetime.now():%Y-%m-%d %H:%M:%S} try {attempt} of {tries}: {failure}",
                file=sys.stderr,
            )
            if not failure.retry or attempt == tries:
                raise failure from None
        wait = RETRY_WAITS[attempt - 1]
        print(f"Trying again in {wait} seconds", file=sys.stderr)
        time.sleep(wait)
    raise AssertionError("unreachable")


def main() -> int:
    """Download the report, then load that same file into the database.

    The database is checked first, so a missing migration is reported before
    logging in to EMIS. Browser options (HEADLESS, SLOW_MO) come from
    ``scraper.settings``. When HEADLESS is false, blocks after loading until
    the browser window is closed or Ctrl+C is pressed.

    Returns:
        int: Exit code. 0 if the report was downloaded and loaded; 1 if the
        database is not migrated, or the download or load failed (the
        failure is recorded in ``etl_runs``).
    """
    db_url = load.database_url()
    load.make_sqlite_dir(db_url)
    try:
        engine = load.get_engine(db_url)
    except load.SchemaOutOfDate as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    started = datetime.now()
    with sync_playwright() as p:
        try:
            browser, page, saved = download_with_retries(p)
        except DownloadFailed as e:
            with engine.begin() as conn:
                load.record_run(
                    conn,
                    report=REPORT,
                    source_file="(not downloaded)",  # the column is required
                    status="failed",
                    error=str(e),
                    started_at=started,
                    finished_at=datetime.now(),
                )
            return 1
        loaded = run_file(engine, saved)

        if not settings.HEADLESS:
            try:
                page.wait_for_event("close", timeout=0)  # wait until the window is closed
            except KeyboardInterrupt:
                pass
        browser.close()
    return 0 if loaded else 1


if __name__ == "__main__":
    sys.exit(main())
