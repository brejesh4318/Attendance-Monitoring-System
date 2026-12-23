from scraper.settings import _bool


def test_bool_parses_truthy(monkeypatch):
    monkeypatch.setenv("X", "Yes")
    assert _bool("X") is True


def test_bool_default(monkeypatch):
    monkeypatch.delenv("X", raising=False)
    assert _bool("X") is False
