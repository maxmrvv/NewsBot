from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient
from telethon.errors import ChannelInvalidError, ChannelPrivateError, UsernameInvalidError

from collector.auth import interactive_login
from collector.media import download_message_media
from config.settings import Settings
from db.database import Database
from filters.content import is_blocked_content

logger = logging.getLogger(__name__)


def session_file_exists(session_path) -> bool:
    from pathlib import Path
    return Path(session_path).with_suffix(".session").exists()


async def create_telethon_client(settings: Settings) -> TelegramClient:
    settings.session_path.parent.mkdir(parents=True, exist_ok=True)
    client = TelegramClient(
        str(settings.session_path),
        settings.telegram_api_id,
        settings.telegram_api_hash,
        device_model=settings.device_model,
        system_version=settings.system_version,
        app_version=settings.app_version,
        lang_code=settings.lang_code,
        system_lang_code=settings.system_lang_code,
        connection_retries=5,
        retry_delay=2,
        auto_reconnect=True,
        flood_sleep_threshold=60,
    )
    return client


async def ensure_telethon_session(client: TelegramClient, settings: Settings) -> None:
    await interactive_login(client, settings)


async def _process_message(
    client: TelegramClient,
    db: Database,
    settings: Settings,
    username: str,
    message,
) -> bool:
    text = (message.text or message.raw_text or "").strip()
    media_type, media_path = await download_message_media(
        client, message, settings.media_dir, username
    )

    if not text and not media_path:
        return False
    if not text and media_path:
        text = "(медиа без подписи)"
    if len(text) < 20 and not media_path:
        return False
    if is_blocked_content(text):
        logger.info("Skipped blocked post from @%s #%s", username, message.id)
        return False

    posted_at = message.date.astimezone(timezone.utc).isoformat()
    return await db.save_post(
        username,
        message.id,
        text,
        posted_at,
        media_type=media_type,
        media_path=media_path,
    )


async def _iter_channel_posts(
    client: TelegramClient,
    db: Database,
    settings: Settings,
    username: str,
    *,
    lookback_hours: int | None = None,
    limit: int | None = None,
) -> int:
    collected = 0
    try:
        entity = await client.get_entity(username)
        title = getattr(entity, "title", None) or username
        await db.conn.execute(
            "UPDATE source_channels SET title = ? WHERE username = ?",
            (title, username),
        )
        await db.conn.commit()

        kwargs: dict = {}
        if limit is not None:
            kwargs["limit"] = limit
        if lookback_hours is not None:
            since = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
            kwargs["offset_date"] = since
            kwargs["reverse"] = True

        async for message in client.iter_messages(entity, **kwargs):
            if await _process_message(client, db, settings, username, message):
                collected += 1
    except (ChannelInvalidError, ChannelPrivateError, UsernameInvalidError) as exc:
        logger.warning("Cannot read channel @%s: %s", username, exc)
    except Exception:
        logger.exception("Error collecting from @%s", username)
    return collected


async def collect_new_posts(
    client: TelegramClient,
    db: Database,
    settings: Settings,
    lookback_hours: int,
) -> int:
    channels = await db.get_enabled_channels()
    if not channels:
        logger.info("No enabled source channels configured")
        return 0

    collected = 0
    for username in channels:
        collected += await _iter_channel_posts(
            client, db, settings, username, lookback_hours=lookback_hours
        )
    return collected


async def collect_recent_posts(
    client: TelegramClient,
    db: Database,
    settings: Settings,
    per_channel: int,
) -> int:
    channels = await db.get_enabled_channels()
    if not channels:
        logger.info("No enabled source channels configured")
        return 0

    collected = 0
    for username in channels:
        collected += await _iter_channel_posts(
            client, db, settings, username, limit=per_channel
        )
    return collected
