"""Tests for the download -> database step of ``python -m scraper``, with a fake browser."""

from unittest.mock import MagicMock

import pytest
from alembic import command
from sqlalchemy import create_engine, func, select

from etl import load
from scraper import __main__ as scraper_main
from tests.test_marked_attendance import school, write_report


@pytest.fixture
def db_url(tmp_path, monkeypatch):
    """Point the scraper at an empty temporary database and replace the browser."""
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(scraper_main, "sync_playwright", MagicMock())
    monkeypatch.setattr(scraper_main.settings, "HEADLESS", True)
    return url


def run_with_download(monkeypatch, path) -> int:
    monkeypatch.setattr(scraper_main, "download_report", lambda page: path)
    return scraper_main.main()


def test_downloaded_report_is_loaded(db_url, tmp_path, monkeypatch):
    command.upgrade(load.alembic_config(db_url), "head")
    # the fallback name download_excel() may use; loading must not depend on the file name
    path = write_report(tmp_path / "attendance_20261221_223000.xlsx", [school("33110100001")])

    assert run_with_download(monkeypatch, path) == 0
    with create_engine(db_url).connect() as conn:
        assert conn.scalar(select(func.count()).select_from(load.fact_attendance)) == 1
        assert conn.scalar(select(load.etl_runs.c.status)) == "ok"


def test_bad_download_is_recorded_and_fails(db_url, tmp_path, monkeypatch):
    command.upgrade(load.alembic_config(db_url), "head")
    path = tmp_path / "bad.xlsx"
    path.write_text("not an Excel file")

    assert run_with_download(monkeypatch, path) == 1
    with create_engine(db_url).connect() as conn:
        assert conn.scalar(select(load.etl_runs.c.status)) == "failed"


def test_unmigrated_database_stops_before_login(db_url, monkeypatch):
    download = MagicMock()
    monkeypatch.setattr(scraper_main, "download_report", download)

    assert scraper_main.main() == 1
    download.assert_not_called()
