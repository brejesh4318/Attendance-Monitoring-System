"""Configuration for the scraper, read from environment variables / ``.env``.

Values:
    BASE_URL, LOGIN_URL, REPORTS_URL: EMIS URLs (LOGIN_URL defaults to BASE_URL).
    USERNAME, PASSWORD: login credentials (env vars APP_USERNAME / APP_PASSWORD).
    HEADLESS: run the browser without a window (default False).
    SLOW_MO: milliseconds to pause between browser actions, for debugging (default 0).
    TIMEOUT_MS: default Playwright timeout in milliseconds (default 30000).
"""

import os

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    """Read an environment variable as a boolean.

    Used to turn flags like ``HEADLESS=true`` into a Python bool.

    Args:
        name: Environment variable name, e.g. ``"HEADLESS"``.
        default: Value to use when the variable is not set.

    Returns:
        bool: True if the value is ``"1"``, ``"true"`` or ``"yes"``
        (case-insensitive, surrounding spaces ignored); otherwise False.

    Example:
        HEADLESS=Yes  -> True
        HEADLESS=0    -> False
        (unset)       -> default
    """
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


BASE_URL = os.getenv("BASE_URL", "")
LOGIN_URL = os.getenv("LOGIN_URL", BASE_URL)
USERNAME = os.getenv("APP_USERNAME", "")
PASSWORD = os.getenv("APP_PASSWORD", "")
HEADLESS = _bool("HEADLESS")
SLOW_MO = int(os.getenv("SLOW_MO", "0"))
TIMEOUT_MS = int(os.getenv("TIMEOUT_MS", "30000"))
REPORTS_URL = os.getenv("REPORTS_URL", "")
