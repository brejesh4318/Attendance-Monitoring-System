from playwright.sync_api import Page, expect

from scraper import settings

from .base_page import BasePage


class LoginPage(BasePage):
    """Page object for the EMIS login screen.

    Used to open the login form and sign in with the credentials from ``.env``.
    """

    def __init__(self, page: Page):
        """Set up locators for the login form fields and button.

        Args:
            page: An open Playwright ``Page`` to drive.

        Returns:
            None. Stores ``username_input``, ``password_input`` and
            ``login_button`` locators on the instance.
        """
        super().__init__(page)
        self.username_input = page.locator("input[formcontrolname='email']")
        self.password_input = page.locator("input[formcontrolname='password']")
        # "Forgot Password" is also a submit button, so match by name
        self.login_button = page.get_by_role("button", name="Login", exact=True)

    def open(self):
        """Open the login page and wait until the form is ready.

        Args:
            None.

        Returns:
            None. Returns once the username field is visible.

        Raises:
            AssertionError: If the username field does not appear in time.
        """
        self.goto(settings.LOGIN_URL)
        expect(self.username_input).to_be_visible()

    def login(self, username: str = settings.USERNAME, password: str = settings.PASSWORD):
        """Fill in the credentials, submit, and wait for the dashboard.

        Call ``open()`` first.

        Args:
            username: Login email/username. Defaults to ``APP_USERNAME`` from ``.env``.
            password: Login password. Defaults to ``APP_PASSWORD`` from ``.env``.

        Returns:
            None. On success the browser is on a ``**/dashboard**`` URL.

        Raises:
            playwright.sync_api.TimeoutError: If the dashboard is not reached
                (e.g. wrong credentials or a slow site).
        """
        # the form is pre-filled with demo values, so fill() overwrites them
        self.username_input.fill(username)
        self.password_input.fill(password)
        self.login_button.click()
        self.page.wait_for_url("**/dashboard**")
