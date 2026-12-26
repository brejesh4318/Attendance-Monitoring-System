import re

import pytest
from playwright.sync_api import expect

from scraper.pages.login_page import LoginPage


@pytest.mark.e2e
def test_login(login_page: LoginPage):
    """End-to-end: logging in with the .env credentials reaches the dashboard.

    Needs network access and valid APP_USERNAME / APP_PASSWORD.

    Args:
        login_page: ``LoginPage`` fixture from ``conftest.py``.

    Returns:
        None. Passes if the final URL contains ``/dashboard``.
    """
    login_page.open()
    login_page.login()
    expect(login_page.page).to_have_url(re.compile(r"/dashboard"))
