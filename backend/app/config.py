from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "Antalya Baraholka API"
    debug: bool = False
    admin_token: str = "change-me-admin-token"
    allowed_origins: str = "*"

    # Storage
    data_dir: str = "./data"
    db_path: str = "./data/baraholka.db"
    media_dir: str = "./data/media"

    # Target Telegram Channel
    telegram_channel: str = "baraholka_antalya_avito"
    # Mode: "auto" (use Telethon if api_id/hash configured, else public web parser),
    # "telethon", "web", or "demo"
    parser_mode: str = "auto"
    sync_interval_seconds: int = 300
    backfill_limit: int = 120
    enable_background_sync: bool = True
    seed_demo_if_empty: bool = True

    # Telegram MTProto (optional, recommended for full author IDs & real-time updates)
    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_session_name: str = "./data/telethon_session"

    # Optional Telegram Bot (to expose /start menu button for the Mini App)
    telegram_bot_token: str = ""
    mini_app_url: str = ""

    # AI Classification & Fraud Analysis (Gemma 4 31B)
    # Provider: "gemini" | "openai" | "heuristic" | "auto"
    ai_provider: str = "auto"
    ai_model: str = "gemma-4-31b-it"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://openrouter.ai/api/v1"
    ai_timeout_seconds: int = 45
    ai_max_retries: int = 2

    # Anti-fraud settings
    username_change_window_days: int = 180
    fraud_webhook_url: str = ""
    fraud_webhook_token: str = ""

    # GitHub Pages static snapshot publishing (no open ports / tunnels required!)
    github_token: str = ""
    github_repo: str = "alchemy-razbor/AvitoAntalya"
    github_data_branch: str = "data"
    github_export_limit: int = 250
    github_publish_on_sync: bool = True
    github_min_publish_interval_seconds: int = 180

    @property
    def cors_origins(self) -> List[str]:
        raw = (self.allowed_origins or "*").strip()
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]

    def ensure_dirs(self) -> None:
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        Path(self.media_dir).mkdir(parents=True, exist_ok=True)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
