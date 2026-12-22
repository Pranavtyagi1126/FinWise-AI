from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from typing import Optional, List


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", case_sensitive=False)

    groq_api_key: Optional[str] = None
    ai_model_name: str = "llama3-8b-8192"
    secret_key: str = "finwise_dev_secret_change_in_production"
    database_url: str = "sqlite:///./finwise.db"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 4320  # 3 days
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    auth_rate_limit_per_minute: int = 150
    api_rate_limit_per_minute: int = 600
    max_upload_bytes: int = 2 * 1024 * 1024  # 2 MB CSV limit
    automation_interval_minutes: int = 15     # scheduler tick while backend runs
    automation_enabled: bool = True           # set false to disable the scheduler thread

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
