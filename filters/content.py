from __future__ import annotations

import re

# Казино, ставки, PVP, гемблинг
_BLOCKED_PATTERNS = [
    r"\bcasino\b",
    r"\bказино\b",
    r"\bказик\b",
    r"\bpvp\b",
    r"\bпвп\b",
    r"\bslots?\b",
    r"\bслоты?\b",
    r"\bрулетк",
    r"\broulette\b",
    r"\bpoker\b",
    r"\bпокер\b",
    r"\bblackjack\b",
    r"\bблэкджек\b",
    r"\bджекпот\b",
    r"\bjackpot\b",
    r"\bбукмекер",
    r"\bставк[аи]",
    r"\bbet(?:ting|winner)?\b",
    r"\b1xbet\b",
    r"\bмелбет\b",
    r"\bfonbet\b",
    r"\bparimatch\b",
    r"\bпари[\s-]?матч\b",
    r"\bазартн",
    r"\bгембл",
    r"\bgambl",
    r"\bвыигр(?:ай|ывай).{0,30}(?:деньг|руб|₽|\$)",
    r"\bton\.?play\b",
    r"\bplay[\s-]?to[\s-]?earn\b",
]

# Реклама / спонсор / партнёрки (чужие)
_AD_PATTERNS = [
    r"#реклама\b",
    r"\bреклама\b",
    r"\berid\b",
    r"реклама\s*\.{0,3}\s*erid",
    r"\bспонсор",
    r"\bsponsored\b",
    r"\baffiliate\b",
    r"\bпартн[её]рск",
    r"\bпромо[\s-]?акци",
    r"по\s+промокоду.{0,40}(?:казино|ставк|bet|slot|pvp)",
    r"\bинвест(?:ируй|иции).{0,40}(?:гарант|доход|прибыл)",
    r"\bкрипто[\s-]?сигнал",
    r"\bтрейдинг[\s-]?сигнал",
]

_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _BLOCKED_PATTERNS + _AD_PATTERNS]


def is_blocked_content(text: str) -> bool:
    if not text or not text.strip():
        return False
    normalized = text.lower().replace("ё", "е")
    return any(pattern.search(normalized) for pattern in _COMPILED)


def filter_posts(posts: list[dict]) -> list[dict]:
    return [p for p in posts if not is_blocked_content(p.get("text", ""))]
