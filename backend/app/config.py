from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    demo_mode: bool = True
    database_url: str = "sqlite:///./lifeguard.db"
    frontend_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"
    cookie_secure: bool = False
    token_encryption_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""
    twilio_daily_template_sid: str = ""
    twilio_alert_template_sid: str = ""
    timezone: str = "Asia/Kolkata"
    scheduler_enabled: bool = True
    sync_interval_minutes: int = 5

    @model_validator(mode="after")
    def validate_live(self):
        ZoneInfo(self.timezone)
        if not self.demo_mode:
            from cryptography.fernet import Fernet

            if not self.database_url.startswith("postgresql"):
                raise ValueError("Live mode requires PostgreSQL")
            Fernet(self.token_encryption_key.encode())
            if not self.google_client_id or not self.google_client_secret or not self.gemini_api_key:
                raise ValueError("Live mode requires Google OAuth and Gemini credentials")
        return self


@lru_cache
def settings():
    return Settings()
