"""Отдельный вход userbot без запуска всего бота: python login.py"""
from __future__ import annotations

import asyncio
import logging
import sys

from collector.auth import interactive_login
from collector.client import create_telethon_client
from config.settings import load_settings

logging.basicConfig(level=logging.INFO)


async def main() -> None:
    settings = load_settings()
    client = await create_telethon_client(settings)
    await client.connect()
    try:
        await interactive_login(client, settings)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
