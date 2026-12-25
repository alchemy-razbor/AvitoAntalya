from typing import Dict, List

CATEGORIES: List[Dict[str, str]] = [
    {"id": "electronics", "name": "Электроника", "emoji": "📱"},
    {"id": "appliances", "name": "Бытовая техника", "emoji": "🧺"},
    {"id": "furniture", "name": "Мебель и дом", "emoji": "🛋️"},
    {"id": "real_estate", "name": "Недвижимость", "emoji": "🏠"},
    {"id": "transport", "name": "Авто и байки", "emoji": "🛵"},
    {"id": "clothing", "name": "Одежда и обувь", "emoji": "👕"},
    {"id": "kids", "name": "Детские товары", "emoji": "🧸"},
    {"id": "sport", "name": "Спорт и отдых", "emoji": "🚲"},
    {"id": "pets", "name": "Животные", "emoji": "🐾"},
    {"id": "services", "name": "Услуги", "emoji": "🛠️"},
    {"id": "free", "name": "Отдам даром", "emoji": "🎁"},
    {"id": "other", "name": "Разное", "emoji": "📦"},
]

CATEGORY_IDS = {c["id"] for c in CATEGORIES}
CATEGORY_MAP = {c["id"]: c for c in CATEGORIES}

ANTALYA_AREAS: List[str] = [
    "Коньяалты",
    "Лара",
    "Муратпаша",
    "Кепез",
    "Дёшемеалты",
    "Аксу",
    "Хурма",
    "Лиман",
    "Сарысу",
    "Унджалы",
    "Гюрсу",
    "Алтынташ",
    "Центр",
]

CURRENCIES: List[str] = ["TRY", "USD", "EUR", "RUB"]
