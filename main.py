from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.handlers import register_handlers
from bot.texts import E
from collector.client import create_telethon_client, ensure_telethon_session
from config.settings import load_settings
from db.database import init_db
from scheduler.runner import DigestScheduler
from services.digest import DigestService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    settings = load_settings()
    db = await init_db(settings)

    telethon = await create_telethon_client(settings)
    await telethon.connect()
    await ensure_telethon_session(telethon, settings)

    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    digest_service = DigestService(settings, db, telethon, bot)
    register_handlers(dp, settings, digest_service)
    scheduler = DigestScheduler(digest_service)

    logger.info("Starting admin bot and scheduler")
    for admin_id in settings.admin_user_ids:
        try:
            await bot.send_message(
                admin_id,
                f"{E['ok']} <b>Бот запущен!</b> {E['bot']}\n\n"
                f"{E['id']} Твой ID: <code>{admin_id}</code>\n"
                f"{E['help']} Напиши /start для списка команд.",
            )
        except Exception:
            logger.warning("Could not notify admin %s on startup", admin_id)

    polling_task = asyncio.create_task(dp.start_polling(bot))
    scheduler_task = asyncio.create_task(scheduler.run())

    try:
        await asyncio.gather(polling_task, scheduler_task)
    except asyncio.CancelledError:
        pass
    finally:
        scheduler.stop()
        await telethon.disconnect()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user")
        sys.exit(0)
