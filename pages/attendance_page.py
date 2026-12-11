from playwright.sync_api import expect
import re
from datetime import datetime
from config import settings
from .base_page import BasePage
from pathlib import Path


class AttendancePage(BasePage):
    def __init__(self, page):
        super().__init__(page)
        # the <p-radiobutton> wrapper whose value attribute is "2" = Other Reports
        self.other_reports_radio = page.locator("p-radiobutton[value='2']")
        self.other_reports_link = page.locator("a", has_text="Other Reports")
        self.report_dropdown = page.locator("p-dropdown").first 
        self.download_badge = page.locator("span.badge", has_text="Download").first# ASSUMPTION: first dropdown on the page

    def open_reports(self):
        self.goto(settings.REPORTS_URL)
        self.page.wait_for_url("**/component/reports**")

    def select_other_reports(self):
        box = self.other_reports_radio.locator(".p-radiobutton-box")
        expect(box).to_be_visible(timeout=60_000)
        box.click()
        expect(box).to_have_class(re.compile("p-highlight"))
        
    def click_other_reports(self):
        expect(self.other_reports_link).to_be_visible(timeout=60_000)
        self.other_reports_link.click()
        
    def select_general_attendance(self):
        self.report_dropdown.click()                                   # open the list
        self.page.get_by_role("option", name="General Attendance").click()
        
    def download_excel(self, dest_dir: str = "downloads") -> Path:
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