from scraper.settings import _bool


def test_bool_parses_truthy(monkeypatch):
    """``_bool`` treats "Yes" (any case) as True.

    Args:
        monkeypatch: pytest fixture used to set the env var ``X``.

    Returns:
        None. Passes if ``_bool("X")`` is True.
    """
    monkeypatch.setenv("X", "Yes")
    assert _bool("X") is True


def test_bool_default(monkeypatch):
    """``_bool`` falls back to its default (False) when the var is unset.

    Args:
        monkeypatch: pytest fixture used to remove the env var ``X``.

    Returns:
        None. Passes if ``_bool("X")`` is False.
    """
    monkeypatch.delenv("X", raising=False)
    assert _bool("X") is False
