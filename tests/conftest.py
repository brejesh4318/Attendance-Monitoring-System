import pytest

from scraper import settings
from scraper.pages.login_page import LoginPage


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """Override pytest-playwright's browser launch options with our settings.

    Args:
        browser_type_launch_args: The default launch options dict provided
            by pytest-playwright.

    Returns:
        dict: The defaults plus ``headless`` and ``slow_mo`` taken from
        ``scraper.settings`` (i.e. from ``.env``).
    """
    return {**browser_type_launch_args, "headless": settings.HEADLESS, "slow_mo": settings.SLOW_MO}


@pytest.fixture
def login_page(page) -> LoginPage:
    """Provide a fresh ``LoginPage`` for each test.

    Args:
        page: The Playwright ``Page`` fixture from pytest-playwright.

    Returns:
        LoginPage: Page object wrapping ``page``; not yet opened.
    """
    return LoginPage(page)
