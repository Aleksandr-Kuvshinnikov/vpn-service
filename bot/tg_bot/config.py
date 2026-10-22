from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str
    api_url: str
    internal_api_token: str
    model_config = SettingsConfigDict(env_file=".env")



settings = Settings()