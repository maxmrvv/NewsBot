from __future__ import annotations

import logging
from pathlib import Path

from telethon import TelegramClient
from telethon.tl.types import (
    DocumentAttributeAnimated,
    DocumentAttributeVideo,
    MessageMediaDocument,
    MessageMediaPhoto,
)

logger = logging.getLogger(__name__)

SUPPORTED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


async def download_message_media(
    client: TelegramClient,
    message,
    media_dir: Path,
    channel_username: str,
) -> tuple[str | None, str | None]:
    """Download photo or video. Returns (media_type, absolute_path)."""
    if not message.media:
        return None, None

    media_dir.mkdir(parents=True, exist_ok=True)
    base = f"{channel_username}_{message.id}"

    if isinstance(message.media, MessageMediaPhoto):
        target = media_dir / f"{base}.jpg"
        path = await client.download_media(message, file=str(target))
        if path:
            return "photo", str(Path(path).resolve())
        return None, None

    if isinstance(message.media, MessageMediaDocument):
        doc = message.media.document
        if not doc:
            return None, None
        is_video = False
        is_gif = False
        for attr in doc.attributes:
            if isinstance(attr, DocumentAttributeVideo):
                is_video = True
            if isinstance(attr, DocumentAttributeAnimated):
                is_gif = True
        if is_gif:
            return None, None
        ext = ".mp4" if is_video else ".bin"
        mime = getattr(doc, "mime_type", "") or ""
        if "image/" in mime and not is_video:
            ext = ".jpg"
            media_type = "photo"
        elif is_video:
            media_type = "video"
        else:
            return None, None
        target = media_dir / f"{base}{ext}"
        path = await client.download_media(message, file=str(target))
        if path:
            return media_type, str(Path(path).resolve())
    return None, None
