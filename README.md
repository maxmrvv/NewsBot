# NewsBot

Telegram-бот для сбора новостей из каналов, переработки через AI (OpenRouter) и отправки готовых постов админу на проверку.

**Стек:** Python 3.12 · [Telethon](https://github.com/LonamiWebs/Telethon) (userbot) · [aiogram 3](https://github.com/aiogram/aiogram) · SQLite · OpenRouter

---

## Возможности

- Чтение публичных каналов через **userbot** (Telethon)
- Сбор постов по расписанию или вручную
- **Несколько готовых постов** за прогон — если в источниках разная тематика
- **Медиа** (фото/видео) из исходников прикладываются к черновику
- Фильтрация **казино, PVP, ставок и рекламы**
- Настраиваемый **стиль** через `prompts/style.txt`
- Админ-бот с командами управления
- Учёт токенов и стоимости OpenRouter

---

## Схема работы

```
Каналы-источники (Telethon)
        ↓
Сбор + фильтр + медиа → SQLite
        ↓
OpenRouter (AI) → 1..N постов в твоём стиле
        ↓
Админ-бот → ты копируешь и публикуешь вручную
```

---

## Требования

- Python **3.11** или **3.12** (не 3.14)
- [API ID / Hash](https://my.telegram.org) для Telethon
- Токен бота от [@BotFather](https://t.me/BotFather)
- Ключ [OpenRouter](https://openrouter.ai)
- VPS или ПК с постоянным запуском

---

## Быстрый старт

```bash
git clone https://github.com/maxmrvv/NewsBot.git
cd NewsBot

python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# заполни .env

python login.py                      # первый вход userbot (если нет session.session)
python main.py                       # запуск
```

---

## Настройка `.env`

| Переменная | Описание |
|---|---|
| `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` | my.telegram.org |
| `TELEGRAM_BOT_TOKEN` | токен админ-бота |
| `ADMIN_USER_IDS` | твой Telegram user id |
| `OPENROUTER_API_KEY` | ключ OpenRouter |
| `OPENROUTER_MODEL` | модель, напр. `google/gemini-2.5-flash` |
| `CHECK_INTERVAL_MINUTES` | интервал автопроверки |
| `LOOKBACK_HOURS` | окно сбора свежих постов |
| `MAX_POSTS_PER_RUN` | макс. готовых постов за раз (1–10) |
| `SESSION_PATH` | путь к сессии userbot (без `.session`) |

Полный шаблон — в [`.env.example`](.env.example).

---

## Команды админ-бота

| Команда | Действие |
|---|---|
| `/start` | список команд + твой ID |
| `/add_channel @channel` | добавить источник |
| `/remove_channel @channel` | удалить источник |
| `/channels` | список источников |
| `/enable_channel` / `/disable_channel` | вкл/выкл источник |
| `/interval 60` | интервал проверки (мин) |
| `/lookback 2` | окно сбора (часы) |
| `/run` | собрать + сгенерировать дайджест |
| `/collect` | только сбор (свежее окно) |
| `/collect 5` | последние 5 постов с канала (для теста) |
| `/test` | тест: 5 старых постов + AI |
| `/test 10` | тест с N постами |
| `/reset_posts` | сброс «использовано» для повторного теста |
| `/status` | статистика и расход |
| `/model` | текущая модель OpenRouter |

---

## Стиль постов

Редактируй [`prompts/style.txt`](prompts/style.txt) — системный промпт для AI.

---

## Запуск на VPS (systemd)

```bash
sudo cp deploy/NewsBot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable NewsBot
sudo systemctl start NewsBot
sudo journalctl -u NewsBot -f
```

Пути в unit-файле: `/root/NewsBot` — поменяй под себя при необходимости.

---

## Структура проекта

```
NewsBot/
├── main.py              # точка входа
├── login.py             # вход userbot
├── bot/                 # aiogram админ-бот
├── collector/           # Telethon: сбор + медиа
├── ai/                  # OpenRouter
├── services/            # дайджест, отправка медиа
├── filters/             # фильтр казино/PVP/рекламы
├── db/                  # SQLite
├── prompts/style.txt    # стиль постов
├── deploy/NewsBot.service
└── data/                # БД и медиа (не в git)
```

---

## Безопасность

- **Не коммить** `.env`, `*.session`, `data/`
- Userbot формально против ToS Telegram — используй отдельный аккаунт
- Смени все ключи, если секреты случайно попали в git

---

## Лицензия

[MIT](LICENSE) © [maxmrvv](https://github.com/maxmrvv)

---

## Автор

**maxmrvv** — [GitHub](https://github.com/maxmrvv)
