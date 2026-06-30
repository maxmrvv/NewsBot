from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

import aiohttp

from config.settings import Settings
from filters.content import is_blocked_content

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
POST_SEPARATOR = "\n\n===POST===\n\n"

EXCLUSION_RULES = """
СТРОГО ИСКЛЮЧИ из результата:
- казино, ставки, букмекеры, слоты, рулетка, гемблинг;
- PVP-игры на деньги, азартные механики;
- чужую рекламу, спонсорские посты, партнёрки, #реклама, erid;
- крипто/трейдинг сигналы и «гарантированный доход».

Если пост из источника только про это — не создавай из него готовый пост.
"""


@dataclass
class GeneratedPost:
    content: str
    topic: str | None = None
    source_indexes: list[int] = field(default_factory=list)
    include_media: bool = True


@dataclass
class AIResult:
    posts: list[GeneratedPost]
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float | None

    @property
    def content(self) -> str:
        return self.posts[0].content if self.posts else ""


def _format_posts_for_prompt(posts: list[dict]) -> str:
    blocks: list[str] = []
    for idx, post in enumerate(posts, start=1):
        channel = post["channel_username"]
        text = post["text"].strip()
        media_note = ""
        if post.get("media_path"):
            kind = post.get("media_type") or "media"
            media_note = f" [{kind}: есть]"
        blocks.append(f"[{idx}] @{channel}{media_note}:\n{text}")
    return "\n\n---\n\n".join(blocks)


def _extract_json(raw: str) -> dict | None:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    elif not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            text = text[start : end + 1]
        else:
            return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _parse_source_indexes(item: dict) -> list[int]:
    raw = item.get("source_indexes") or item.get("sources") or []
    if not isinstance(raw, list):
        return []
    result: list[int] = []
    for x in raw:
        try:
            result.append(int(x))
        except (TypeError, ValueError):
            continue
    return result


def _parse_posts_from_response(raw: str) -> list[GeneratedPost]:
    data = _extract_json(raw)
    if data and isinstance(data.get("posts"), list):
        result: list[GeneratedPost] = []
        for item in data["posts"]:
            if isinstance(item, dict):
                content = str(item.get("content", "")).strip()
                topic = str(item.get("topic", "")).strip() or None
                source_indexes = _parse_source_indexes(item)
                include_media = bool(item.get("include_media", True))
            else:
                content = str(item).strip()
                topic = None
                source_indexes = []
                include_media = True
            if content and not is_blocked_content(content):
                result.append(
                    GeneratedPost(
                        content=content,
                        topic=topic,
                        source_indexes=source_indexes,
                        include_media=include_media,
                    )
                )
        if result:
            return result

    if POST_SEPARATOR in raw:
        parts = [p.strip() for p in raw.split(POST_SEPARATOR) if p.strip()]
        return [
            GeneratedPost(content=p)
            for p in parts
            if p and not is_blocked_content(p)
        ]

    cleaned = raw.strip()
    if cleaned and not is_blocked_content(cleaned):
        return [GeneratedPost(content=cleaned)]
    return []


async def generate_digests(
    settings: Settings,
    style_prompt: str,
    posts: list[dict],
    max_posts: int,
) -> AIResult:
    if not posts:
        raise ValueError("No posts to summarize")

    user_content = (
        f"Вот посты из источников ({len(posts)} шт.).\n"
        f"Проанализируй их и подготовь от 1 до {max_posts} готовых постов для моего канала.\n\n"
        f"{EXCLUSION_RULES}\n\n"
        "Правила группировки:\n"
        "- Разная тематика → отдельные посты (не смешивай несвязанное).\n"
        "- Одна тема / одна новость → один пост.\n"
        "- Скучное или слабое — пропусти, не включай.\n"
        "- Каждый пост — самостоятельный и готов к публикации.\n"
        "- Если у исходника есть медиа — укажи source_indexes и include_media: true.\n\n"
        "Формат ответа — ТОЛЬКО валидный JSON:\n"
        '{"posts": [{"topic": "тема", "content": "текст", '
        '"source_indexes": [1, 2], "include_media": true}, ...]}\n\n'
        "Исходные посты:\n\n"
        + _format_posts_for_prompt(posts)
    )

    full_style = style_prompt + "\n\n" + EXCLUSION_RULES

    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": full_style},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.7,
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/tg-news-digest",
        "X-Title": "TG News Digest",
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(OPENROUTER_URL, json=payload, headers=headers) as resp:
            body = await resp.json()
            if resp.status != 200:
                error = body.get("error", body)
                raise RuntimeError(f"OpenRouter error {resp.status}: {error}")

    raw = body["choices"][0]["message"]["content"].strip()
    parsed = _parse_posts_from_response(raw)
    if not parsed:
        raise RuntimeError("AI вернул пустой ответ или всё отфильтровано")

    parsed = parsed[:max_posts]
    usage = body.get("usage", {})
    prompt_tokens = int(usage.get("prompt_tokens", 0))
    completion_tokens = int(usage.get("completion_tokens", 0))
    cost = usage.get("cost")
    cost_usd = float(cost) if cost is not None else None

    return AIResult(
        posts=parsed,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cost_usd=cost_usd,
    )


generate_digest = generate_digests


def load_style_prompt(path) -> str:
    return path.read_text(encoding="utf-8").strip()
