from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from telethon import TelegramClient

from ai.openrouter import generate_digests, load_style_prompt
from bot.texts import E, digest_footer, digest_header
from collector.client import collect_new_posts, collect_recent_posts
from config.settings import Settings
from db.database import Database
from filters.content import filter_posts
from services.media_sender import media_paths_from_sources, send_digest_message

logger = logging.getLogger(__name__)

SETTING_INTERVAL = "check_interval_minutes"
SETTING_LOOKBACK = "lookback_hours"


class DigestService:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        telethon: TelegramClient,
        bot: Bot,
    ) -> None:
        self.settings = settings
        self.db = db
        self.telethon = telethon
        self.bot = bot
        self._running = False

    async def get_interval_minutes(self) -> int:
        raw = await self.db.get_setting(SETTING_INTERVAL)
        if raw is None:
            return self.settings.check_interval_minutes
        return max(5, int(raw))

    async def set_interval_minutes(self, minutes: int) -> int:
        minutes = max(5, minutes)
        await self.db.set_setting(SETTING_INTERVAL, str(minutes))
        return minutes

    async def get_lookback_hours(self) -> int:
        raw = await self.db.get_setting(SETTING_LOOKBACK)
        if raw is None:
            return self.settings.lookback_hours
        return max(1, int(raw))

    async def set_lookback_hours(self, hours: int) -> int:
        hours = max(1, hours)
        await self.db.set_setting(SETTING_LOOKBACK, str(hours))
        return hours

    async def _generate_and_send(self, unused: list[dict]) -> dict:
        filtered = filter_posts(unused)
        if not filtered:
            return {
                "digest_created": 0,
                "message": f"{E['warn']} После фильтра (казино/PVP/реклама) постов не осталось",
            }

        style_prompt = load_style_prompt(self.settings.style_prompt_path)
        ai_result = await generate_digests(
            self.settings,
            style_prompt,
            filtered,
            max_posts=self.settings.max_posts_per_run,
        )

        total_posts = len(ai_result.posts)
        per_post_tokens = (ai_result.prompt_tokens + ai_result.completion_tokens) // max(
            total_posts, 1
        )
        per_post_cost = (
            ai_result.cost_usd / total_posts if ai_result.cost_usd is not None else None
        )

        digest_ids: list[int] = []
        for idx, post in enumerate(ai_result.posts, start=1):
            digest_id = await self.db.save_digest(
                content=post.content,
                source_count=len(filtered),
                prompt_tokens=ai_result.prompt_tokens if idx == 1 else None,
                completion_tokens=ai_result.completion_tokens if idx == 1 else None,
                cost_usd=ai_result.cost_usd if idx == 1 else None,
            )
            digest_ids.append(digest_id)

            media = media_paths_from_sources(
                post.source_indexes,
                filtered,
                include_media=post.include_media,
            )
            header = digest_header(
                digest_id,
                len(filtered),
                per_post_tokens,
                per_post_cost,
                index=idx,
                total=total_posts,
                topic=post.topic,
            )
            footer = digest_footer(digest_id)
            await self._notify_admins_post(
                post.content,
                header=header,
                footer=footer,
                media=media,
            )

        post_ids = [p["id"] for p in unused]
        await self.db.mark_posts_used(post_ids)

        return {
            "digest_created": total_posts,
            "digest_ids": digest_ids,
            "sources": len(filtered),
            "filtered_out": len(unused) - len(filtered),
        }

    async def run_cycle(self, force_digest: bool = False) -> dict:
        if self._running:
            return {"skipped": True, "reason": "already_running"}

        self._running = True
        run_id = await self.db.start_check_run()
        posts_collected = 0
        digest_created = 0
        error: str | None = None

        try:
            lookback = await self.get_lookback_hours()
            posts_collected = await collect_new_posts(
                self.telethon, self.db, self.settings, lookback
            )

            since = (datetime.now(timezone.utc) - timedelta(hours=lookback)).isoformat()
            unused = await self.db.get_unused_posts(since)
            unused = filter_posts(unused)

            if not unused:
                return {
                    "posts_collected": posts_collected,
                    "digest_created": 0,
                    "message": f"{E['info']} Новых постов для дайджеста нет",
                }

            if not force_digest and len(unused) < 2:
                return {
                    "posts_collected": posts_collected,
                    "digest_created": 0,
                    "message": (
                        f"{E['collect']} Собрано <b>{len(unused)}</b> пост(ов), "
                        f"ждём больше материала"
                    ),
                }

            result = await self._generate_and_send(unused)
            digest_created = result.get("digest_created", 0)
            if digest_created == 0 and result.get("message"):
                return {"posts_collected": posts_collected, **result}
            return {"posts_collected": posts_collected, **result}
        except Exception as exc:
            error = str(exc)
            logger.exception("Digest cycle failed")
            await self._notify_admins_error(error)
            return {"error": error, "posts_collected": posts_collected}
        finally:
            await self.db.finish_check_run(run_id, posts_collected, digest_created, error)
            self._running = False

    async def run_test_cycle(self, posts_limit: int = 5) -> dict:
        if self._running:
            return {"skipped": True, "reason": "already_running"}

        self._running = True
        run_id = await self.db.start_check_run()
        posts_collected = 0
        digest_created = 0
        error: str | None = None

        try:
            posts_collected = await collect_recent_posts(
                self.telethon, self.db, self.settings, posts_limit
            )

            unused = await self.db.get_latest_posts(posts_limit, only_unused=True)
            if len(unused) < posts_limit:
                unused = await self.db.get_latest_posts(posts_limit, only_unused=False)
            unused = filter_posts(unused)

            if not unused:
                return {
                    "posts_collected": posts_collected,
                    "digest_created": 0,
                    "message": (
                        f"{E['warn']} Постов не найдено (или всё отфильтровано). "
                        f"Добавь каналы: /add_channel @username"
                    ),
                }

            result = await self._generate_and_send(unused)
            digest_created = result.get("digest_created", 0)

            return {
                "posts_collected": posts_collected,
                **result,
                "message": (
                    f"{E['ok']} Тест: <b>{len(unused)}</b> исходных → "
                    f"<b>{digest_created}</b> готовых постов"
                ),
            }
        except Exception as exc:
            error = str(exc)
            logger.exception("Test cycle failed")
            await self._notify_admins_error(error)
            return {"error": error, "posts_collected": posts_collected}
        finally:
            await self.db.finish_check_run(run_id, posts_collected, digest_created, error)
            self._running = False

    async def _notify_admins_post(
        self,
        content: str,
        *,
        header: str,
        footer: str,
        media: list[tuple[str, str]],
    ) -> None:
        for admin_id in self.settings.admin_user_ids:
            try:
                await send_digest_message(
                    self.bot,
                    admin_id,
                    header=header,
                    content=content,
                    footer=footer,
                    media=media,
                )
            except Exception:
                logger.exception("Failed to notify admin %s", admin_id)

    async def _notify_admins_error(self, error: str) -> None:
        for admin_id in self.settings.admin_user_ids:
            try:
                await self.bot.send_message(
                    admin_id, f"{E['no']} <b>Ошибка при сборе дайджеста</b>\n\n{error}"
                )
            except Exception:
                logger.exception("Failed to notify admin %s about error", admin_id)
