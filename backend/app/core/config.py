from pathlib import Path


from pydantic_settings import BaseSettings, SettingsConfigDict




BASE_DIR = Path(__file__).resolve().parents[3]


ENV_PATH = BASE_DIR / '.env'


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding='utf-8',
        extra='ignore'
    )

    db_host: str
    db_port: int = 5432
    db_user: str
    db_password: str
    db_name: str
    jwt_secret:str
    jwt_algorithm:str
    access_token_ttl_minutes:int
    refresh_token_ttl_days:int
    cookie_secure: bool = False

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )



settings = Settings()



