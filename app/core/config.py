from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str = ""

    db_host: str = "localhost"
    db_port: int = 5432
    db_user: str = "lagrange"
    db_password: str = "lagrange_pass"
    db_name: str = "lagrange_db"

    mail_imap_host: str = ""
    mail_smtp_host: str = ""
    mail_smtp_port: int = 465
    mail_user: str = ""
    mail_password: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


settings = Settings()