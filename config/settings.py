from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    telegram_api_id: int
    telegram_api_hash: str
    telegram_bot_token: str
    telegram_phone: str | None
    admin_user_ids: tuple[int, ...]
    openrouter_api_key: str
    openrouter_model: str
    check_interval_minutes: int
    lookback_hours: int
    database_path: Path
    session_path: Path
    media_dir: Path
    output_channel_username: str | None
    style_prompt_path: Path
    device_model: str
    system_version: str
    app_version: str
    lang_code: str
    system_lang_code: str
    max_posts_per_run: int


def _parse_admin_ids(raw: str) -> tuple[int, ...]:
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part:
            ids.append(int(part))
    if not ids:
        raise ValueError("ADMIN_USER_IDS must contain at least one user id")
    return tuple(ids)


def load_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")

    api_id = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    admin_ids = os.getenv("ADMIN_USER_IDS", "").strip()
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    model = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-chat").strip()

    missing = [
        name
        for name, value in [
            ("TELEGRAM_API_ID", api_id),
            ("TELEGRAM_API_HASH", api_hash),
            ("TELEGRAM_BOT_TOKEN", bot_token),
            ("ADMIN_USER_IDS", admin_ids),
            ("OPENROUTER_API_KEY", openrouter_key),
        ]
        if not value
    ]
    if missing:
        raise ValueError(
            f"Missing required env vars: {', '.join(missing)}. "
            f"Copy .env.example to .env and fill in values."
        )

    db_path = PROJECT_ROOT / os.getenv("DATABASE_PATH", "data/bot.db")
    session_path = PROJECT_ROOT / os.getenv("SESSION_PATH", "session")
    output_channel = os.getenv("OUTPUT_CHANNEL_USERNAME", "").strip() or None
    phone = os.getenv("TELEGRAM_PHONE", "").strip() or None

    return Settings(
        telegram_api_id=int(api_id),
        telegram_api_hash=api_hash,
        telegram_bot_token=bot_token,
        telegram_phone=phone,
        admin_user_ids=_parse_admin_ids(admin_ids),
        openrouter_api_key=openrouter_key,
        openrouter_model=model,
        check_interval_minutes=max(5, int(os.getenv("CHECK_INTERVAL_MINUTES", "60"))),
        lookback_hours=max(1, int(os.getenv("LOOKBACK_HOURS", "1"))),
        database_path=db_path,
        session_path=session_path,
        media_dir=PROJECT_ROOT / os.getenv("MEDIA_PATH", "data/media"),
        output_channel_username=output_channel,
        style_prompt_path=PROJECT_ROOT / "prompts" / "style.txt",
        device_model=os.getenv("TELEGRAM_DEVICE_MODEL", "Telegram Desktop"),
        system_version=os.getenv("TELEGRAM_SYSTEM_VERSION", "Windows 10"),
        app_version=os.getenv("TELEGRAM_APP_VERSION", "5.9.0 x64"),
        lang_code=os.getenv("TELEGRAM_LANG_CODE", "ru"),
        system_lang_code=os.getenv("TELEGRAM_SYSTEM_LANG_CODE", "ru-RU"),
        max_posts_per_run=max(1, min(10, int(os.getenv("MAX_POSTS_PER_RUN", "5")))),
    )
