from __future__ import annotations

import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import FSInputFile, InputMediaPhoto, InputMediaVideo

logger = logging.getLogger(__name__)
CAPTION_LIMIT = 1024


def media_paths_from_sources(
    source_indexes: list[int],
    source_posts: list[dict],
    *,
    include_media: bool,
) -> list[tuple[str, str]]:
    """Return list of (media_type, absolute_path)."""
    if not include_media:
        return []

    paths: list[tuple[str, str]] = []
    indexes = source_indexes or (
        list(range(1, len(source_posts) + 1)) if len(source_posts) == 1 else []
    )

    for idx in indexes:
        if not (1 <= idx <= len(source_posts)):
            continue
        post = source_posts[idx - 1]
        media_path = post.get("media_path")
        media_type = post.get("media_type") or "photo"
        if media_path and Path(media_path).exists():
            paths.append((media_type, media_path))

    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for item in paths:
        if item[1] not in seen:
            seen.add(item[1])
            unique.append(item)
    return unique


async def send_digest_message(
    bot: Bot,
    admin_id: int,
    *,
    header: str,
    content: str,
    footer: str,
    media: list[tuple[str, str]],
) -> None:
    full_text = header + content + footer

    if not media:
        await _send_text_chunks(bot, admin_id, full_text, header, content, footer)
        return

    photos = [(t, p) for t, p in media if t == "photo"]
    videos = [(t, p) for t, p in media if t == "video"]

    if len(photos) > 1:
        album = [
            InputMediaPhoto(media=FSInputFile(path)) for _, path in photos[:10]
        ]
        await bot.send_media_group(admin_id, album)
        await _send_text_chunks(bot, admin_id, full_text, header, content, footer)
        return

    if len(photos) == 1:
        path = photos[0][1]
        caption = full_text if len(full_text) <= CAPTION_LIMIT else header[:CAPTION_LIMIT]
        await bot.send_photo(admin_id, FSInputFile(path), caption=caption)
        if len(full_text) > CAPTION_LIMIT:
            await _send_text_chunks(
                bot, admin_id, full_text, header, content, footer, skip_header_in_first=True
            )
        return

    if len(videos) == 1:
        path = videos[0][1]
        caption = full_text if len(full_text) <= CAPTION_LIMIT else header[:CAPTION_LIMIT]
        await bot.send_video(admin_id, FSInputFile(path), caption=caption)
        if len(full_text) > CAPTION_LIMIT:
            await _send_text_chunks(
                bot, admin_id, full_text, header, content, footer, skip_header_in_first=True
            )
        return

    await _send_text_chunks(bot, admin_id, full_text, header, content, footer)


async def _send_text_chunks(
    bot: Bot,
    admin_id: int,
    full_text: str,
    header: str,
    content: str,
    footer: str,
    *,
    skip_header_in_first: bool = False,
) -> None:
    if len(full_text) <= 4096:
        if skip_header_in_first:
            remainder = content + footer
            for i in range(0, len(remainder), 4000):
                await bot.send_message(admin_id, remainder[i : i + 4000])
        else:
            await bot.send_message(admin_id, full_text)
        return

    await bot.send_message(admin_id, header)
    for chunk_start in range(0, len(content), 4000):
        await bot.send_message(admin_id, content[chunk_start : chunk_start + 4000])
    await bot.send_message(admin_id, footer)
