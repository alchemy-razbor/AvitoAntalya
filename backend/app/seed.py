import json
from datetime import datetime, timedelta, timezone

from .config import settings
from .database import db_session, utc_now_iso
from .fraud import normalize_text_hash


def seed_demo_data_if_empty() -> int:
    """
    Populates SQLite with realistic Antalya classifieds and seller 6-month username history
    so the Mini App works immediately before live Telegram credentials are connected.
    """
    with db_session() as conn:
        count = conn.execute("SELECT COUNT(*) AS cnt FROM listings").fetchone()["cnt"]
        if count > 0:
            return 0

        now = datetime.now(timezone.utc)
        channel = settings.telegram_channel

        sellers = [
            {
                "seller_key": "uid:101001",
                "telegram_user_id": 101001,
                "username": "elena_antalya",
                "display_name": "Елена К.",
                "phones": ["+90 532 111 22 33"],
                "first_seen": (now - timedelta(days=210)).isoformat(),
                "last_seen": (now - timedelta(hours=2)).isoformat(),
                "posts_count": 14,
                "u_changes": 0,
                "n_changes": 0,
                "risk_score": 5,
                "risk_level": "low",
                "risk_flags": [],
                "history": [
                    ("elena_antalya", "Елена К.", "telethon", (now - timedelta(days=210)).isoformat()),
                ],
            },
            {
                "seller_key": "uid:202002",
                "telegram_user_id": 202002,
                "username": "dmitry_konyaalti",
                "display_name": "Дмитрий",
                "phones": ["+90 533 444 55 66"],
                "first_seen": (now - timedelta(days=190)).isoformat(),
                "last_seen": (now - timedelta(hours=5)).isoformat(),
                "posts_count": 9,
                "u_changes": 0,
                "n_changes": 0,
                "risk_score": 8,
                "risk_level": "low",
                "risk_flags": [],
                "history": [
                    ("dmitry_konyaalti", "Дмитрий", "telethon", (now - timedelta(days=190)).isoformat()),
                ],
            },
            {
                "seller_key": "uid:303003",
                "telegram_user_id": 303003,
                "username": "fast_apple_tr",
                "display_name": "Apple Outlet TR",
                "phones": ["+90 555 000 11 99"],
                "first_seen": (now - timedelta(days=140)).isoformat(),
                "last_seen": (now - timedelta(hours=1)).isoformat(),
                "posts_count": 12,
                "u_changes": 3,
                "n_changes": 2,
                "risk_score": 86,
                "risk_level": "high",
                "risk_flags": [
                    {"code": "username_changes_frequent", "severity": "high", "label": "Смена ника 3× за 6 мес."},
                    {"code": "name_changes_frequent", "severity": "medium", "label": "Смена имени 2× за 6 мес."},
                    {"code": "ai_scam_signal", "severity": "high", "label": "Подозрительно низкая цена и требование задатка"},
                ],
                "history": [
                    ("crypto_alex_99", "Alex USDT", "observer", (now - timedelta(days=140)).isoformat()),
                    ("lara_rent_fast", "Lara Homes", "observer", (now - timedelta(days=95)).isoformat()),
                    ("antalya_tech_sale", "Tech Sale", "observer", (now - timedelta(days=42)).isoformat()),
                    ("fast_apple_tr", "Apple Outlet TR", "telethon", (now - timedelta(days=6)).isoformat()),
                ],
            },
            {
                "seller_key": "uid:404004",
                "telegram_user_id": 404004,
                "username": "maria_home_lara",
                "display_name": "Мария (Лара)",
                "phones": [],
                "first_seen": (now - timedelta(days=120)).isoformat(),
                "last_seen": (now - timedelta(hours=8)).isoformat(),
                "posts_count": 4,
                "u_changes": 1,
                "n_changes": 0,
                "risk_score": 32,
                "risk_level": "medium",
                "risk_flags": [
                    {"code": "username_change_recent", "severity": "medium", "label": "Менял @username за последние 6 мес."},
                ],
                "history": [
                    ("masha_old_2025", "Мария", "observer", (now - timedelta(days=120)).isoformat()),
                    ("maria_home_lara", "Мария (Лара)", "telethon", (now - timedelta(days=25)).isoformat()),
                ],
            },
        ]

        for s in sellers:
            conn.execute(
                """
                INSERT INTO sellers (
                    seller_key, telegram_user_id, username, display_name,
                    phone_hints, first_seen_at, last_seen_at, posts_count,
                    username_changes_180d, name_changes_180d, risk_score, risk_level, risk_flags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s["seller_key"],
                    s["telegram_user_id"],
                    s["username"],
                    s["display_name"],
                    json.dumps(s["phones"], ensure_ascii=False),
                    s["first_seen"],
                    s["last_seen"],
                    s["posts_count"],
                    s["u_changes"],
                    s["n_changes"],
                    s["risk_score"],
                    s["risk_level"],
                    json.dumps(s["risk_flags"], ensure_ascii=False),
                ),
            )
            for un, nm, src, obs in s["history"]:
                conn.execute(
                    """
                    INSERT INTO seller_history (seller_key, telegram_user_id, username, display_name, source, observed_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (s["seller_key"], s["telegram_user_id"], un, nm, src, obs),
                )

        demo_listings = [
            {
                "msg_id": 9001,
                "seller_key": "uid:101001",
                "title": "MacBook Air M2 16/512GB",
                "text": "Продаю MacBook Air M2 16/512GB, цвет Midnight. Состояние идеальное, батарея 96%, полный комплект с коробкой и чеком. Любые проверки при встрече в Коньяалты (Лиман). Цена 36 000 TL, небольшой торг.",
                "category": "electronics",
                "subcategory": "Ноутбуки",
                "price": 36000,
                "currency": "TRY",
                "negotiable": True,
                "free": False,
                "condition": "used",
                "area": "Лиман",
                "un": "elena_antalya",
                "phone": "+90 532 111 22 33",
                "photos": ["https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=800&q=80"],
                "ai_scam": 4,
                "ai_reasons": [],
                "risk_score": 5,
                "risk_level": "low",
                "risk_flags": [],
                "hours_ago": 2,
            },
            {
                "msg_id": 9002,
                "seller_key": "uid:303003",
                "title": "iPhone 16 Pro Max 256GB срочно",
                "text": "Срочно продаю iPhone 16 Pro Max 256GB, абсолютно новый запечатанный! Цена всего 12 000 TL, улетаю сегодня ночью. Без личной встречи — отправляю курьером после предоплаты 3000 TL за бронь. Писать @fast_apple_tr",
                "category": "electronics",
                "subcategory": "Смартфоны",
                "price": 12000,
                "currency": "TRY",
                "negotiable": False,
                "free": False,
                "condition": "new",
                "area": "Лара",
                "un": "fast_apple_tr",
                "phone": "+90 555 000 11 99",
                "photos": ["https://images.unsplash.com/photo-1592750475338-74b7b21085ab?w=800&q=80"],
                "ai_scam": 92,
                "ai_reasons": [
                    "Нереально низкая цена для новой модели iPhone",
                    "Требование предоплаты до осмотра товара",
                    "Отказ от личной встречи (ссылка на срочный отъезд)",
                ],
                "risk_score": 86,
                "risk_level": "high",
                "risk_flags": [
                    {"code": "username_changes_frequent", "severity": "high", "label": "Смена ника 3× за 6 мес."},
                    {"code": "name_changes_frequent", "severity": "medium", "label": "Смена имени 2× за 6 мес."},
                    {"code": "ai_scam_signal", "severity": "high", "label": "Требование предоплаты до осмотра"},
                ],
                "hours_ago": 1,
            },
            {
                "msg_id": 9003,
                "seller_key": "uid:202002",
                "title": "Угловой диван IKEA с ящиком",
                "text": "Продаём удобный угловой диван IKEA светло-серого цвета. Раскладывается, есть вместительный ящик для белья. Самовывоз из Коньяалты (Хурма). Покупали год назад за 24 000 TL, отдаём за 11 500 TL.",
                "category": "furniture",
                "subcategory": "Диваны",
                "price": 11500,
                "currency": "TRY",
                "negotiable": True,
                "free": False,
                "condition": "used",
                "area": "Хурма",
                "un": "dmitry_konyaalti",
                "phone": "+90 533 444 55 66",
                "photos": ["https://images.unsplash.com/photo-1555041469-a586c61ea9bc?w=800&q=80"],
                "ai_scam": 2,
                "ai_reasons": [],
                "risk_score": 4,
                "risk_level": "low",
                "risk_flags": [],
                "hours_ago": 5,
            },
            {
                "msg_id": 9004,
                "seller_key": "uid:202002",
                "title": "Скутер Honda PCX 125 (2023)",
                "text": "Продам ухоженный скутер Honda PCX 125, 2023 год, пробег 6400 км. Все ТО вовремя, турецкие документы и страховка в порядке. В комплекте два шлема и кофр. Осмотр в Коньяалты.",
                "category": "transport",
                "subcategory": "Скутеры",
                "price": 2450,
                "currency": "EUR",
                "negotiable": True,
                "free": False,
                "condition": "used",
                "area": "Коньяалты",
                "un": "dmitry_konyaalti",
                "phone": "+90 533 444 55 66",
                "photos": ["https://images.unsplash.com/photo-1558981403-c5f9899a28bc?w=800&q=80"],
                "ai_scam": 5,
                "ai_reasons": [],
                "risk_score": 6,
                "risk_level": "low",
                "risk_flags": [],
                "hours_ago": 7,
            },
            {
                "msg_id": 9005,
                "seller_key": "uid:404004",
                "title": "Кофемашина DeLonghi Magnifica",
                "text": "Автоматическая кофемашина DeLonghi Magnifica S. Работает отлично, декальцинация делалась регулярно. Находится в Ларе, можно проверить и попробовать эспрессо на месте.",
                "category": "appliances",
                "subcategory": "Кофемашины",
                "price": 8500,
                "currency": "TRY",
                "negotiable": False,
                "free": False,
                "condition": "used",
                "area": "Лара",
                "un": "maria_home_lara",
                "phone": None,
                "photos": ["https://images.unsplash.com/photo-1517668808822-9ebb02f2a0e6?w=800&q=80"],
                "ai_scam": 8,
                "ai_reasons": [],
                "risk_score": 32,
                "risk_level": "medium",
                "risk_flags": [
                    {"code": "username_change_recent", "severity": "medium", "label": "Менял @username за последние 6 мес."},
                ],
                "hours_ago": 8,
            },
            {
                "msg_id": 9006,
                "seller_key": "uid:101001",
                "title": "Городской велосипед 28″ + замок",
                "text": "Продам отличный городской велосипед с корзинкой и надёжным U-замком. Передачи переключаются мягко, идеально для набережной Коньяалты. 4 200 TL.",
                "category": "sport",
                "subcategory": "Велосипеды",
                "price": 4200,
                "currency": "TRY",
                "negotiable": True,
                "free": False,
                "condition": "used",
                "area": "Коньяалты",
                "un": "elena_antalya",
                "phone": "+90 532 111 22 33",
                "photos": ["https://images.unsplash.com/photo-1485965120184-e220f721d03e?w=800&q=80"],
                "ai_scam": 2,
                "ai_reasons": [],
                "risk_score": 5,
                "risk_level": "low",
                "risk_flags": [],
                "hours_ago": 14,
            },
            {
                "msg_id": 9007,
                "seller_key": "uid:101001",
                "title": "Детские книги на русском (12 шт)",
                "text": "Отдам даром пакет детских книг на русском языке (возраст 3–6 лет), состояние хорошее. Забирать в Лимане вечером после 18:00.",
                "category": "free",
                "subcategory": "Книги",
                "price": None,
                "currency": None,
                "negotiable": False,
                "free": True,
                "condition": "used",
                "area": "Лиман",
                "un": "elena_antalya",
                "phone": None,
                "photos": ["https://images.unsplash.com/photo-1512820790803-83ca734da794?w=800&q=80"],
                "ai_scam": 0,
                "ai_reasons": [],
                "risk_score": 0,
                "risk_level": "low",
                "risk_flags": [],
                "hours_ago": 18,
            },
            {
                "msg_id": 9008,
                "seller_key": "uid:404004",
                "title": "Аренда студии 1+0 в Муратпаша",
                "text": "Сдам уютную студию в центре (Муратпаша) на длительный срок от 6 месяцев. Есть вся мебель, кондиционер, стиральная машина. Депозит 1 месяц. Без комиссии.",
                "category": "real_estate",
                "subcategory": "Долгосрочная аренда",
                "price": 19000,
                "currency": "TRY",
                "negotiable": False,
                "free": False,
                "condition": None,
                "area": "Муратпаша",
                "un": "maria_home_lara",
                "phone": None,
                "photos": ["https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=800&q=80"],
                "ai_scam": 10,
                "ai_reasons": [],
                "risk_score": 32,
                "risk_level": "medium",
                "risk_flags": [
                    {"code": "username_change_recent", "severity": "medium", "label": "Менял @username за последние 6 мес."},
                ],
                "hours_ago": 24,
            },
        ]

        now_iso = utc_now_iso()
        for item in demo_listings:
            posted_at = (now - timedelta(hours=item["hours_ago"])).isoformat()
            conn.execute(
                """
                INSERT INTO listings (
                    channel, message_id, telegram_url, seller_key,
                    title, description, raw_text, category, subcategory,
                    price, currency, is_negotiable, is_free, condition, city_area,
                    contact_username, contact_phone, photos,
                    ai_confidence, ai_model, ai_summary, ai_scam_score, ai_scam_reasons,
                    risk_score, risk_level, risk_flags, is_ad_relevant, text_hash,
                    posted_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    channel,
                    item["msg_id"],
                    f"https://t.me/{channel}/{item['msg_id']}",
                    item["seller_key"],
                    item["title"],
                    item["text"],
                    item["text"],
                    item["category"],
                    item["subcategory"],
                    item["price"],
                    item["currency"],
                    1 if item["negotiable"] else 0,
                    1 if item["free"] else 0,
                    item["condition"],
                    item["area"],
                    item["un"],
                    item["phone"],
                    json.dumps(item["photos"], ensure_ascii=False),
                    0.94,
                    settings.ai_model,
                    item["text"][:140],
                    item["ai_scam"],
                    json.dumps(item["ai_reasons"], ensure_ascii=False),
                    item["risk_score"],
                    item["risk_level"],
                    json.dumps(item["risk_flags"], ensure_ascii=False),
                    normalize_text_hash(item["text"]),
                    posted_at,
                    now_iso,
                    now_iso,
                ),
            )

        conn.execute(
            """
            INSERT OR REPLACE INTO sync_state (channel, last_message_id, last_sync_at, last_status, last_error, total_synced)
            VALUES (?, 9008, ?, 'demo', NULL, ?)
            """,
            (channel, now_iso, len(demo_listings)),
        )
        return len(demo_listings)
