from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BOT_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    bot_token: str
    api_url: str
    internal_api_token: str
    model_config = SettingsConfigDict(env_file=BOT_ENV)


settings = Settings()
