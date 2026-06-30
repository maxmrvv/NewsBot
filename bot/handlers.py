from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, TelegramObject

from bot.texts import E
from config.settings import Settings
from db.database import get_db
from services.digest import DigestService

logger = logging.getLogger(__name__)


class AdminMiddleware(BaseMiddleware):
    def __init__(self, admin_ids: tuple[int, ...]) -> None:
        self.admin_ids = admin_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or user.id not in self.admin_ids:
            if isinstance(event, Message):
                await event.answer(f"{E['lock']} Нет доступа.")
            return None
        return await handler(event, data)


def register_handlers(dp: Dispatcher, settings: Settings, digest_service: DigestService) -> None:
    dp.message.middleware(AdminMiddleware(settings.admin_user_ids))

    @dp.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        user_id = message.from_user.id if message.from_user else "?"
        await message.answer(
            f"{E['wave']} <b>Привет!</b> {E['bot']} Админ-бот новостного дайджеста.\n\n"
            f"{E['id']} Твой Telegram ID: <code>{user_id}</code>\n\n"
            f"{E['gear']} <b>Команды:</b>\n"
            f"{E['stats']} /status — статистика\n"
            f"{E['channel']} /channels — список источников\n"
            f"{E['add']} /add_channel @channel — добавить источник\n"
            f"{E['remove']} /remove_channel @channel — удалить\n"
            f"{E['on']} /enable_channel @channel — включить\n"
            f"{E['off']} /disable_channel @channel — выключить\n"
            f"{E['clock']} /interval 60 — интервал проверки (мин)\n"
            f"{E['time']} /lookback 1 — окно сбора (часы)\n"
            f"{E['run']} /run — собрать и сгенерировать дайджест\n"
            f"{E['collect']} /collect — только сбор без ИИ\n"
            f"🧪 /test — тест: 5 последних постов + дайджест\n"
            f"🧪 /test 10 — тест с N постами\n"
            f"♻️ /reset_posts — сбросить «использовано» для повторного теста\n"
            f"{E['ai']} /model — модель OpenRouter"
        )

    @dp.message(Command("status"))
    async def cmd_status(message: Message) -> None:
        db = get_db()
        stats = await db.get_stats()
        interval = await digest_service.get_interval_minutes()
        lookback = await digest_service.get_lookback_hours()
        await message.answer(
            f"{E['stats']} <b>Статус системы</b>\n\n"
            f"{E['channel']} Каналов-источников: <b>{stats['channels']}</b>\n"
            f"{E['collect']} Постов в базе: <b>{stats['posts_total']}</b>\n"
            f"{E['info']} Неиспользованных: <b>{stats['posts_unused']}</b>\n"
            f"{E['digest']} Дайджестов отправлено: <b>{stats['digests']}</b>\n"
            f"{E['money']} Расход OpenRouter: <b>${stats['total_cost_usd']:.6f}</b>\n"
            f"{E['clock']} Интервал проверки: <b>{interval} мин</b>\n"
            f"{E['time']} Окно сбора: <b>{lookback} ч</b>"
        )

    @dp.message(Command("channels"))
    async def cmd_channels(message: Message) -> None:
        db = get_db()
        channels = await db.list_channels()
        if not channels:
            await message.answer(
                f"{E['warn']} Каналы не добавлены.\n"
                f"{E['add']} Используй: /add_channel @username"
            )
            return
        lines = [f"{E['channel']} <b>Источники:</b>\n"]
        for ch in channels:
            status = f"{E['on']} вкл" if ch["enabled"] else f"{E['off']} выкл"
            title = ch["title"] or ch["username"]
            lines.append(f"• @{ch['username']} — {title} [{status}]")
        await message.answer("\n".join(lines))

    @dp.message(Command("add_channel"))
    async def cmd_add_channel(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer(f"{E['info']} Использование: /add_channel @channel")
            return
        username = parts[1].strip()
        db = get_db()
        added = await db.add_channel(username)
        if added:
            await message.answer(f"{E['ok']} Канал <b>{username}</b> добавлен.")
        else:
            await message.answer(f"{E['warn']} Канал <b>{username}</b> уже в списке.")

    @dp.message(Command("remove_channel"))
    async def cmd_remove_channel(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer(f"{E['info']} Использование: /remove_channel @channel")
            return
        username = parts[1].strip()
        db = get_db()
        removed = await db.remove_channel(username)
        if removed:
            await message.answer(f"{E['ok']} Канал <b>{username}</b> удалён.")
        else:
            await message.answer(f"{E['no']} Канал <b>{username}</b> не найден.")

    @dp.message(Command("enable_channel"))
    async def cmd_enable_channel(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer(f"{E['info']} Использование: /enable_channel @channel")
            return
        ok = await get_db().set_channel_enabled(parts[1].strip(), True)
        await message.answer(
            f"{E['on']} Канал включён." if ok else f"{E['no']} Канал не найден."
        )

    @dp.message(Command("disable_channel"))
    async def cmd_disable_channel(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer(f"{E['info']} Использование: /disable_channel @channel")
            return
        ok = await get_db().set_channel_enabled(parts[1].strip(), False)
        await message.answer(
            f"{E['off']} Канал выключен." if ok else f"{E['no']} Канал не найден."
        )

    @dp.message(Command("interval"))
    async def cmd_interval(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            current = await digest_service.get_interval_minutes()
            await message.answer(
                f"{E['clock']} Текущий интервал: <b>{current} мин</b>\n"
                f"{E['info']} Использование: /interval 60"
            )
            return
        try:
            minutes = int(parts[1].strip())
        except ValueError:
            await message.answer(f"{E['warn']} Укажи число минут, например: /interval 30")
            return
        minutes = await digest_service.set_interval_minutes(minutes)
        await message.answer(f"{E['ok']} Интервал проверки: <b>{minutes} мин</b>")

    @dp.message(Command("lookback"))
    async def cmd_lookback(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            current = await digest_service.get_lookback_hours()
            await message.answer(
                f"{E['time']} Текущее окно: <b>{current} ч</b>\n"
                f"{E['info']} Использование: /lookback 2"
            )
            return
        try:
            hours = int(parts[1].strip())
        except ValueError:
            await message.answer(f"{E['warn']} Укажи число часов, например: /lookback 2")
            return
        hours = await digest_service.set_lookback_hours(hours)
        await message.answer(f"{E['ok']} Окно сбора постов: <b>{hours} ч</b>")

    @dp.message(Command("run"))
    async def cmd_run(message: Message) -> None:
        await message.answer(f"{E['run']} Запускаю сбор и генерацию дайджеста...")
        result = await digest_service.run_cycle(force_digest=True)
        if result.get("skipped"):
            await message.answer(f"{E['warn']} Уже выполняется другой цикл.")
            return
        if error := result.get("error"):
            await message.answer(f"{E['no']} Ошибка: {error}")
            return
        if msg := result.get("message"):
            await message.answer(f"{E['info']} {msg}")
            return
        digest_ids = result.get("digest_ids", [])
        if digest_ids:
            ids_text = ", ".join(f"#{i}" for i in digest_ids)
            await message.answer(
                f"{E['ok']} Готово!\n"
                f"{E['collect']} Собрано исходников: <b>{result.get('posts_collected', 0)}</b>\n"
                f"{E['digest']} Создано постов: <b>{len(digest_ids)}</b> {E['id']} {ids_text} {E['spark']}"
            )
        else:
            await message.answer(
                f"{E['ok']} Собрано постов: <b>{result.get('posts_collected', 0)}</b>\n"
                f"{E['info']} Дайджест не создан — мало материала."
            )

    @dp.message(Command("collect"))
    async def cmd_collect(message: Message) -> None:
        from collector.client import collect_new_posts, collect_recent_posts

        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1 and parts[1].strip().isdigit():
            n = max(1, min(50, int(parts[1].strip())))
            await message.answer(
                f"{E['collect']} Собираю последние <b>{n}</b> постов с каждого канала..."
            )
            count = await collect_recent_posts(
                digest_service.telethon, get_db(), digest_service.settings, n
            )
            await message.answer(
                f"{E['ok']} Добавлено в базу: <b>{count}</b> новых постов "
                f"(старые тоже, без лимита по времени)"
            )
            return

        await message.answer(f"{E['collect']} Собираю посты из каналов...")
        lookback = await digest_service.get_lookback_hours()
        count = await collect_new_posts(
            digest_service.telethon, get_db(), digest_service.settings, lookback
        )
        await message.answer(f"{E['ok']} Собрано новых постов: <b>{count}</b>")

    @dp.message(Command("test"))
    async def cmd_test(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        limit = 5
        if len(parts) > 1 and parts[1].strip().isdigit():
            limit = max(1, min(20, int(parts[1].strip())))

        await message.answer(
            f"🧪 {E['run']} Тест: последние <b>{limit}</b> постов с каналов → дайджест..."
        )
        result = await digest_service.run_test_cycle(posts_limit=limit)
        if result.get("skipped"):
            await message.answer(f"{E['warn']} Уже выполняется другой цикл.")
            return
        if error := result.get("error"):
            await message.answer(f"{E['no']} Ошибка: {error}")
            return
        if msg := result.get("message"):
            await message.answer(msg)
            return
        digest_ids = result.get("digest_ids", [])
        if digest_ids:
            ids_text = ", ".join(f"#{i}" for i in digest_ids)
            await message.answer(
                f"{E['digest']} Отправлено <b>{len(digest_ids)}</b> пост(ов): {ids_text} {E['spark']}"
            )

    @dp.message(Command("reset_posts"))
    async def cmd_reset_posts(message: Message) -> None:
        count = await get_db().reset_posts_used()
        await message.answer(
            f"{E['ok']} Сброшено пометок «использовано»: <b>{count}</b>\n"
            f"{E['info']} Теперь /test снова возьмёт старые посты."
        )

    @dp.message(Command("model"))
    async def cmd_model(message: Message) -> None:
        await message.answer(
            f"{E['ai']} Модель OpenRouter:\n<code>{settings.openrouter_model}</code>"
        )

    @dp.message(F.text)
    async def fallback(message: Message) -> None:
        await message.answer(f"{E['help']} Неизвестная команда. Напиши /start")
