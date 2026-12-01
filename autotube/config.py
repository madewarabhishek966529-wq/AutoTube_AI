"""Application configuration using pydantic-settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- app ---
    APP_ENV: str = "dev"
    ADMIN_PASSWORD_HASH: str = ""
    SESSION_SECRET: str = "change-me-in-production"
    FERNET_KEY: str = ""
    DATABASE_URL: str = "sqlite:///data/autotube.db"

    TIMEZONE: str = "Asia/Kolkata"
    CREATE_TIME: str = "16:30"
    PUBLISH_TIME: str = "19:00"
    REVIEW_MODE: bool = True
    NICHE: str = "science and space explainers"
    LANGUAGE: str = "en"

    # --- llm ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = ""
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = ""
    OLLAMA_MODEL: str = ""

    # --- media ---
    PEXELS_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""
    TTS_ENGINE: str = "kokoro"
    KOKORO_VOICE: str = "af_heart"
    WHISPER_MODEL: str = "base"

    # --- youtube ---
    YT_CLIENT_SECRET_FILE: str = "data/client_secret.json"
    YT_TOKEN_FILE: str = "data/yt_token.enc"
    YT_CATEGORY_ID: str = "28"
    YT_CONTAINS_SYNTHETIC_MEDIA: bool = False

    # --- notify ---
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # --- derived ---
    STORAGE_ROOT: str = "storage"
    DATA_ROOT: str = "data"


settings = Settings()