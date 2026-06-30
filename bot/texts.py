from __future__ import annotations

# Эмодзи-метки для сообщений админ-бота
E = {
    "bot": "🤖",
    "wave": "👋",
    "ok": "✅",
    "no": "❌",
    "warn": "⚠️",
    "info": "ℹ️",
    "lock": "🔒",
    "stats": "📊",
    "channel": "📡",
    "add": "➕",
    "remove": "➖",
    "on": "🟢",
    "off": "🔴",
    "time": "⏱️",
    "clock": "🕐",
    "run": "🚀",
    "collect": "📥",
    "digest": "📰",
    "ai": "🧠",
    "money": "💰",
    "tokens": "🔢",
    "sources": "📚",
    "id": "🆔",
    "copy": "📋",
    "spark": "✨",
    "gear": "⚙️",
    "help": "❓",
    "divider": "━━━━━━━━━━━━━━━━━━━━",
}


def digest_header(
    digest_id: int,
    source_count: int,
    tokens: int,
    cost_usd: float | None,
    *,
    index: int = 1,
    total: int = 1,
    topic: str | None = None,
) -> str:
    cost_line = f"${cost_usd:.6f}" if cost_usd is not None else "н/д"
    title = f"{E['digest']} <b>Готовый пост</b> {E['id']} <code>#{digest_id}</code>"
    if total > 1:
        title += f" <i>({index}/{total})</i>"
    if topic:
        title += f"\n🏷 <i>{topic}</i>"
    return (
        f"{title}\n\n"
        f"{E['sources']} Источников в пакете: <b>{source_count}</b>\n"
        f"{E['tokens']} Токены: <b>{tokens}</b>\n"
        f"{E['money']} Стоимость: <b>{cost_line}</b>\n\n"
        f"{E['copy']} Скопируй текст ниже и опубликуй вручную:\n"
        f"{E['divider']}\n\n"
    )


def digest_footer(digest_id: int) -> str:
    return f"\n\n{E['divider']}\n{E['id']} ID дайджеста: <code>#{digest_id}</code>"
