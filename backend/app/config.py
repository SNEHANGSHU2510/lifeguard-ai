from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    demo_mode: bool = False
    database_url: str = "sqlite:///./lifeguard.db"
    frontend_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"
    cookie_secure: bool = False
    token_encryption_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    telegram_bot_token: str = ""
    twilio_trial_mode: bool = False
    twilio_trial_template_sid: str = ""
    twilio_sandbox_mode: bool = False
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""
    twilio_daily_template_sid: str = ""
    twilio_alert_template_sid: str = ""
    timezone: str = "Asia/Kolkata"
    scheduler_enabled: bool = True
    sync_interval_minutes: int = 5
    sync_recent_days: int = Field(default=30, ge=1, le=365)
    sync_batch_size: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def validate_live(self):
        ZoneInfo(self.timezone)
        if self.twilio_trial_mode and self.twilio_sandbox_mode:
            raise ValueError("Choose either TWILIO_TRIAL_MODE or TWILIO_SANDBOX_MODE, not both")
        return self

    def live_setup_errors(self):
        if self.demo_mode:
            return []
        from cryptography.fernet import Fernet

        missing = []
        if not self.database_url.startswith("postgresql"):
            missing.append("DATABASE_URL (Supabase PostgreSQL connection string)")
        try:
            Fernet(self.token_encryption_key.encode())
        except (ValueError, TypeError):
            missing.append("TOKEN_ENCRYPTION_KEY")
        for key in ("google_client_id", "google_client_secret", "gemini_api_key"):
            if not getattr(self, key):
                missing.append(key.upper())
        return missing


@lru_cache
def settings():
    return Settings()
