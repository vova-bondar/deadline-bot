import pytest
from pydantic import ValidationError

from deadline_bot.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("BOT_TOKEN", "DATABASE_URL", "TZ"):
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_defaults():
    settings = make_settings()
    assert settings.bot_token is None
    assert settings.database_url == "sqlite:///deadlines.db"
    assert settings.tz == "Europe/Moscow"


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TZ", "Asia/Yekaterinburg")
    settings = make_settings()
    assert settings.require_token() == "123:abc"
    assert settings.tz == "Asia/Yekaterinburg"


def test_unknown_timezone_rejected():
    with pytest.raises(ValidationError):
        make_settings(tz="Mars/Olympus")


def test_missing_token_has_clear_error():
    with pytest.raises(RuntimeError, match="BOT_TOKEN"):
        make_settings().require_token()


def test_token_hidden_in_repr():
    assert "123:abc" not in repr(make_settings(bot_token="123:abc"))
