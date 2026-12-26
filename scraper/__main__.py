"""Log in to EMIS and download the General Attendance report.

Run:  python -m scraper
With HEADLESS=false the browser stays open afterwards (close it or press Ctrl+C to finish).
"""

from playwright.sync_api import sync_playwright

from scraper import settings
from scraper.pages.attendance_page import AttendancePage
from scraper.pages.login_page import LoginPage


def main() -> None:
    """Run the full scrape: launch browser, log in, download the report.

    Steps: open Chromium -> log in -> go to Reports -> choose Other Reports ->
    General Attendance -> download the Excel file into ``downloads/``.
    Browser options (HEADLESS, SLOW_MO) come from ``scraper.settings``.

    Args:
        None.

    Returns:
        None. Prints the dashboard URL, the saved file path and the reports
        URL to the console. When HEADLESS is false, blocks until the browser
        window is closed or Ctrl+C is pressed.

    Raises:
        playwright.sync_api.TimeoutError / AssertionError: If any step of the
            login or download flow fails to complete in time.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=settings.HEADLESS, slow_mo=settings.SLOW_MO)
        page = browser.new_page(no_viewport=True)
        login = LoginPage(page)
        login.open()
        login.login()
        print("Logged in:", page.url)

        attendance = AttendancePage(page)
        attendance.open_reports()
        attendance.select_other_reports()
        attendance.click_other_reports()
        attendance.select_general_attendance()
        saved = attendance.download_excel()
        print("Downloaded:", saved)
        print("On reports page:", page.url)

        if not settings.HEADLESS:
            try:
                page.wait_for_event("close", timeout=0)  # wait until the window is closed
            except KeyboardInterrupt:
                pass
        browser.close()


if __name__ == "__main__":
    main()
