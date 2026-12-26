from playwright.sync_api import Page

from scraper import settings


class BasePage:
    """Shared parent for all page objects (Page Object Model).

    Holds the Playwright ``Page`` and applies the project-wide default timeout,
    so every subclass (LoginPage, AttendancePage, ...) behaves consistently.
    """

    def __init__(self, page: Page):
        """Wrap a Playwright page and set its default timeout.

        Args:
            page: An open Playwright ``Page`` (browser tab) to drive.

        Returns:
            None. Sets ``self.page`` and applies ``settings.TIMEOUT_MS`` as the
            default timeout for every wait/click/fill on this page.
        """
        self.page = page
        self.page.set_default_timeout(settings.TIMEOUT_MS)

    def goto(self, url: str):
        """Navigate the browser tab to a URL.

        Args:
            url: Absolute URL to open (e.g. ``settings.LOGIN_URL``).

        Returns:
            None. Waits until the page's load event fires.

        Raises:
            playwright.sync_api.TimeoutError: If the page does not load in time.
        """
        self.page.goto(url)
