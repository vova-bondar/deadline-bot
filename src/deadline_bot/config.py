from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: SecretStr | None = None
    database_url: str = "sqlite:///deadlines.db"
    tz: str = "Europe/Moscow"
    log_level: str = "INFO"

    @field_validator("tz")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown timezone: {value}") from error
        return value

    def require_token(self) -> str:
        if self.bot_token is None:
            raise RuntimeError("BOT_TOKEN is not set, see .env.example")
        return self.bot_token.get_secret_value()
