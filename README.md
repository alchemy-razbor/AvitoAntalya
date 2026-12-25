# Анталья Барахолка — Telegram Mini App (агрегатор как Avito)

Автоматический агрегатор объявлений из Telegram-канала [`@baraholka_antalya_avito`](https://t.me/baraholka_antalya_avito):
- **Бэкенд (Docker на вашем сервере)**: FastAPI + SQLite + парсер канала (Telethon MTProto или веб-превью `t.me/s/...`) + AI-классификация **Gemma 4 31B** + антифрод-модуль.
- **Фронтенд (GitHub Pages)**: React + TypeScript + Tailwind CSS, адаптация под Telegram WebApp SDK (лента как в Avito, категории, фильтры, избранное, вкладка антифрода).

## Как работает проверка на мошенничество (6 месяцев)

Telegram API и MTProto **не отдают ретроспективную историю смены `@username` до начала наблюдения**, поэтому антифрод работает в 3 слоя:
1. **Собственный журнал `seller_history` (окно 180 дней)**: при каждом наблюдении продавца (особенно с `user_id` через Telethon) фиксируются смены `@username` и отображаемого имени.
2. **Поведенческие сигналы**: дубли текста с разных аккаунтов, повтор одного телефона на разных аккаунтах, всплеск публикаций за 24 ч.
3. **AI-скоринг Gemma 4 31B**: анализ текста на предоплату/задаток до осмотра, отказ от личной встречи, нереально низкую цену, фишинг/крипто-спам.
4. *(Опционально)* Подключаемый внешний webhook `FRAUD_WEBHOOK_URL` для сторонних источников репутации.

## 1. Запуск бэкенда в Docker

```bash
cp .env.example .env
# Заполните GEMINI_API_KEY (или OPENAI_API_KEY + OPENAI_BASE_URL)
# и ALLOWED_ORIGINS (ваш URL на GitHub Pages)
docker compose up -d --build
```

Проверка:
- `GET http://localhost:8000/api/health`
- `GET http://localhost:8000/api/listings`
- Ручной запуск синхронизации:
  ```bash
  curl -X POST http://localhost:8000/api/sync -H "X-Admin-Token: ВАШ_ADMIN_TOKEN"
  ```

> Для Telegram Mini App нужен **HTTPS**. Поставьте перед портом `8000` Caddy или Nginx с Let's Encrypt (например `https://api.your-domain.com`).

## 2. Подключение Telethon (для точного трекинга `user_id`)

Если `TELEGRAM_API_ID` и `TELEGRAM_API_HASH` не заданы, парсер автоматически работает в режиме `web` (`https://t.me/s/baraholka_antalya_avito`).
Чтобы видеть числовые `user_id` и скачивать фото напрямую через MTProto:
1. Получите `api_id` и `api_hash` на https://my.telegram.org.
2. Заполните их в `.env` и выполните один раз интерактивный вход:
   ```bash
   docker compose run --rm backend python -c "import asyncio; from app.parser import fetch_telethon_posts; asyncio.run(fetch_telethon_posts('baraholka_antalya_avito', 1))"
   ```
   После создания файла сессии в `./data/telethon_session.session` фоновый парсер заработает автоматически.

## 3. Деплой Mini App на GitHub Pages

1. Запушьте репозиторий на GitHub (ветка `main`).
2. В настройках репозитория: **Settings → Pages → Source: GitHub Actions**.
3. Добавьте переменную **Settings → Secrets and variables → Actions → Variables**:
   - `VITE_API_URL` = `https://api.your-domain.com`
4. Запустите workflow `Deploy Mini App to GitHub Pages` (или сделайте `git push`).

Даже без указанного `VITE_API_URL` фронтенд сразу откроется в **Demo-режиме**, а адрес сервера можно указать прямо в интерфейсе (иконка шестерёнки) или через `?api=https://api.your-domain.com`.
