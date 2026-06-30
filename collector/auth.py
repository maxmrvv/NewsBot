from __future__ import annotations

import asyncio
import logging
import sys

from telethon import TelegramClient
from telethon.errors import (
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)
from telethon.tl.types.auth import SentCodeTypeApp, SentCodeTypeSms, SentCodeTypeCall

from config.settings import Settings

logger = logging.getLogger(__name__)


def _code_type_label(sent_type) -> str:
    if isinstance(sent_type, SentCodeTypeApp):
        return "в приложение Telegram (чат «Telegram»)"
    if isinstance(sent_type, SentCodeTypeSms):
        return "по SMS"
    if isinstance(sent_type, SentCodeTypeCall):
        return "голосовым звонком"
    return "на указанный номер"


async def _read_line(prompt: str) -> str:
    return await asyncio.to_thread(input, prompt)


async def interactive_login(client: TelegramClient, settings: Settings) -> None:
    if await client.is_user_authorized():
        me = await client.get_me()
        logger.info("Session OK: %s (@%s)", me.first_name, me.username or "-")
        return

    print("\n" + "=" * 50)
    print("  Вход в Telegram (userbot)")
    print("=" * 50)
    print(
        f"\nFingerprint: {settings.device_model} | "
        f"{settings.system_version} | app {settings.app_version}"
    )
    print(
        "\nВажно: код чаще всего приходит НЕ по SMS, а в приложение Telegram"
        "\n       → открой Telegram на телефоне → чат «Telegram» / «Избранное»"
    )
    print(
        "\nЕсли сессия создана в другом приложении (другой api_id/hash),"
        "\nудали session.session и войди заново с этими api_id/hash из .env"
    )

    phone = settings.telegram_phone
    if phone:
        print(f"\nНомер из .env: {phone}")
        use = (await _read_line("Использовать этот номер? [Y/n]: ")).strip().lower()
        if use in ("n", "no", "н", "нет"):
            phone = ""
    if not phone:
        phone = (await _read_line("\nНомер (+79991234567): ")).strip()
    if not phone.startswith("+"):
        phone = "+" + phone.lstrip("+")

    force_sms = False
    sent = None

    while True:
        try:
            sent = await client.send_code_request(phone, force_sms=force_sms)
            break
        except PhoneNumberInvalidError:
            print("Неверный номер. Формат: +79991234567")
            phone = (await _read_line("Номер (+79991234567): ")).strip()
            if not phone.startswith("+"):
                phone = "+" + phone.lstrip("+")
        except Exception as exc:
            print(f"Ошибка отправки кода: {exc}")
            raise

    delivery = _code_type_label(sent.type)
    print(f"\nКод отправлен {delivery}.")
    if isinstance(sent.type, SentCodeTypeApp):
        print("Проверь Telegram на телефоне — чат «Telegram», не SMS!")

    attempts = 0
    while attempts < 5:
        code = (await _read_line("\nКод (или r=повтор, s=SMS, q=выход): ")).strip()
        if code.lower() in ("q", "quit", "exit"):
            print("Выход.")
            sys.exit(1)
        if code.lower() in ("r", "resend", "повтор"):
            force_sms = False
            sent = await client.send_code_request(phone, force_sms=force_sms)
            print(f"Код отправлен повторно {_code_type_label(sent.type)}.")
            continue
        if code.lower() in ("s", "sms"):
            force_sms = True
            sent = await client.send_code_request(phone, force_sms=True)
            print(f"Запрошена отправка {_code_type_label(sent.type)}.")
            continue

        code = code.replace("-", "").replace(" ", "")
        if not code.isdigit():
            print("Код — только цифры.")
            continue

        try:
            await client.sign_in(phone=phone, code=code, phone_code_hash=sent.phone_code_hash)
            break
        except SessionPasswordNeededError:
            pwd = await _read_line("Включена 2FA. Введи пароль: ")
            await client.sign_in(password=pwd)
            break
        except PhoneCodeExpiredError:
            print("Код истёк. Отправляю новый...")
            sent = await client.send_code_request(phone, force_sms=force_sms)
            print(f"Новый код отправлен {_code_type_label(sent.type)}.")
        except PhoneCodeInvalidError:
            attempts += 1
            print(f"Неверный код. Попыток осталось: {5 - attempts}")
        except Exception as exc:
            print(f"Ошибка входа: {exc}")
            raise

    me = await client.get_me()
    print(f"\nВход выполнен: {me.first_name} (@{me.username or 'без username'})")
    print(f"Сессия сохранена: {settings.session_path}.session\n")
