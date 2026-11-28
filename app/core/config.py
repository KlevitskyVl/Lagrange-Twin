from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
import os
from dotenv import load_dotenv


load_dotenv()
class DatabaseSettings(BaseSettings):
    host: str
    user: str
    password: str
    database: str
    port: int

    model_config = SettingsConfigDict(env_prefix="DB_", extra="ignore")

class MailSettings(BaseSettings):
    imap_host: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str

    model_config = SettingsConfigDict(env_prefix="MAIL_", extra="ignore")

class Settings(BaseSettings):
    bot_token: str = os.getenv("TG_BOT_TOKEN")
    timezone: str = "Europe/Moscow"
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    mail: MailSettings = Field(default_factory=MailSettings)
    openai_key: str = os.getenv("OPENAI_API_KEY")

    model_config = SettingsConfigDict(
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db.user}:{self.db.password}"
            f"@{self.db.host}:{self.db.port}/{self.db.database}"
        )


settings = Settings()