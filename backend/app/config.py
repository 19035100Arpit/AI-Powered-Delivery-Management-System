"""Application configuration, read from environment variables (12-factor style).

We use pydantic-settings so every field is typed and validated at startup —
a wrong/missing DATABASE_URL fails fast instead of at the first request.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Tell pydantic to read the .env file in the backend/ directory (if present).
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Database ---
    # SQLAlchemy connection string. Postgres on Supabase in production,
    # MariaDB/MySQL for local development in this workspace.
    database_url: str = "mysql+pymysql://root@localhost:3306/delivery"

    # --- Auth / cookies ---
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 480
    frontend_origin: str = "http://localhost:3000"
    cookie_secure: bool = False      # true in production (HTTPS only)
    cookie_samesite: str = "lax"     # "none" in production if truly cross-site

    # --- LLM (free tier, OpenAI-compatible) ---
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_max_steps: int = 5


settings = Settings()
