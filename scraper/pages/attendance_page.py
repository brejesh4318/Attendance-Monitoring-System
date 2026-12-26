import re
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page, expect

from scraper import settings

from .base_page import BasePage


class AttendancePage(BasePage):
    """Page object for the EMIS Reports screen.

    Used (after logging in) to pick "Other Reports" -> "General Attendance" and
    download the report as an Excel file. Call the methods in this order:
    ``open_reports`` -> ``select_other_reports`` -> ``click_other_reports`` ->
    ``select_general_attendance`` -> ``download_excel``.
    """

    def __init__(self, page: Page):
        """Set up locators for the controls on the Reports page.

        Args:
            page: An open, already logged-in Playwright ``Page``.

        Returns:
            None. Stores ``other_reports_radio``, ``other_reports_link``,
            ``report_dropdown`` and ``download_badge`` locators.
        """
        super().__init__(page)
        # the <p-radiobutton> wrapper whose value attribute is "2" = Other Reports
        self.other_reports_radio = page.locator("p-radiobutton[value='2']")
        self.other_reports_link = page.locator("a", has_text="Other Reports")
        # ASSUMPTION: first dropdown on the page
        self.report_dropdown = page.locator("p-dropdown").first
        self.download_badge = page.locator("span.badge", has_text="Download").first

    def open_reports(self):
        """Navigate to the Reports page.

        Args:
            None.

        Returns:
            None. Returns once the URL matches ``**/component/reports**``.

        Raises:
            playwright.sync_api.TimeoutError: If the Reports page is not reached.
        """
        self.goto(settings.REPORTS_URL)
        self.page.wait_for_url("**/component/reports**")

    def select_other_reports(self):
        """Tick the "Other Reports" radio button and confirm it is selected.

        Args:
            None.

        Returns:
            None. Returns once the radio box has the ``p-highlight`` class.

        Raises:
            AssertionError: If the radio is not visible within 60 s, or does
                not become selected after clicking.
        """
        box = self.other_reports_radio.locator(".p-radiobutton-box")
        expect(box).to_be_visible(timeout=60_000)
        box.click()
        expect(box).to_have_class(re.compile("p-highlight"))

    def click_other_reports(self):
        """Click the "Other Reports" link to show the report picker.

        Args:
            None.

        Returns:
            None.

        Raises:
            AssertionError: If the link is not visible within 60 s.
        """
        expect(self.other_reports_link).to_be_visible(timeout=60_000)
        self.other_reports_link.click()

    def select_general_attendance(self):
        """Open the report dropdown and choose "General Attendance".

        Args:
            None.

        Returns:
            None. The General Attendance report is selected and its
            Download button becomes available.

        Raises:
            playwright.sync_api.TimeoutError: If the dropdown or the option
                cannot be found.
        """
        self.report_dropdown.click()  # open the list
        self.page.get_by_role("option", name="General Attendance").click()

    def download_excel(self, dest_dir: str = "downloads") -> Path:
        """Click "Download" and save the report file to disk.

        If the site's suggested filename is not ``.xlsx``/``.xls``, the file
        is saved as ``attendance_YYYYMMDD_HHMMSS.xlsx`` instead.

        Args:
            dest_dir: Folder to save into; created if it does not exist.
                Defaults to ``"downloads"`` (relative to the working directory).

        Returns:
            Path: Location of the saved Excel file, e.g.
            ``downloads/General_Attendance.xlsx``.

        Raises:
            AssertionError: If the Download button is not visible within 60 s.
            playwright.sync_api.TimeoutError: If the download does not start
                within 120 s.
        """
        Path(dest_dir).mkdir(parents=True, exist_ok=True)

        expect(self.download_badge).to_be_visible(timeout=60_000)
        with self.page.expect_download(timeout=120_000) as download_info:
            self.download_badge.click()
        download = download_info.value

        name = Path(download.suggested_filename)
        if name.suffix.lower() not in (".xlsx", ".xls"):
            name = Path(f"attendance_{datetime.now():%Y%m%d_%H%M%S}.xlsx")

        target = Path(dest_dir) / name
        download.save_as(target)
        return target
