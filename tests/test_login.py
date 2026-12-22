import re

import pytest
from playwright.sync_api import expect

from scraper.pages.login_page import LoginPage


@pytest.mark.e2e
def test_login(login_page: LoginPage):
    login_page.open()
    login_page.login()
    expect(login_page.page).to_have_url(re.compile(r"/dashboard"))
