# EMIS Nilgiris Assistant

Scrapes reports from the EMIS portal, loads them into a database, and answers questions about them.

## Layout

    scraper/   Playwright page objects + entry point (python -m scraper)
    etl/       parse + validate downloaded reports (Phase 1)
    api/       FastAPI backend (Phase 4)
    evals/     golden question set + graders (Phase 3)
    tests/     unit tests; tests marked e2e hit the live portal

## Setup

    py -3.13 -m venv venv
    .\venv\Scripts\activate
    pip install -e ".[dev]"
    playwright install chromium
    pre-commit install
    copy .env.example .env   # then fill in values

## Run

    python -m scraper            # log in and download General Attendance
    pytest                       # unit tests (what CI runs)
    pytest -m e2e --headed       # live login test against EMIS
