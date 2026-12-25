import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field

from .categories import ANTALYA_AREAS, CATEGORIES, CATEGORY_IDS
from .config import settings

logger = logging.getLogger(__name__)


class ListingAIResult(BaseModel):
    is_ad_relevant: bool = True
    title: str = "Объявление"
    category: str = "other"
    subcategory: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    is_negotiable: bool = False
    is_free: bool = False
    condition: Optional[str] = None
    city_area: Optional[str] = None
    contact_username: Optional[str] = None
    contact_phone: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_confidence: float = 0.5
    ai_scam_score: int = Field(default=0, ge=0, le=100)
    ai_scam_reasons: List[str] = Field(default_factory=list)
    ai_model: str = "heuristic-fallback"


CATEGORY_GUIDE = "\n".join(f"- {c['id']}: {c['name']}" for c in CATEGORIES)

SYSTEM_PROMPT = f"""Ты — AI-аналитик объявлений русскоязычной барахолки в Анталье (аналог Авито).
Извлеки структурированные данные из текста поста и оцени признаки мошенничества.

Доступные категории (используй строго один из id):
{CATEGORY_GUIDE}

Правила:
1. Если пост НЕ является объявлением о продаже/покупке/аренде/услуге/отдаче вещи (например реклама канала, спам, чат, оффтоп), поставь is_ad_relevant = false.
2. title — короткий понятный заголовок как на Авито (3-7 слов, без эмодзи и капса).
3. price — число без пробелов (null если цена не указана или договорная без цифры).
4. currency — строго одно из: TRY, USD, EUR, RUB (₺/TL/лир/лиры -> TRY, $/долл -> USD, €/евро -> EUR, ₽/руб -> RUB) или null.
5. condition — "new" (новое), "used" (б/у), "refurbished" или null.
6. city_area — район Антальи на русском (например: Коньяалты, Лара, Муратпаша, Кепез, Лиман, Хурма, Сарысу, Унджалы, Алтынташ, Дёшемеалты, Аксу, Центр) или null.
7. contact_username — Telegram username без @ если указан в тексте, иначе null.
8. contact_phone — телефон если указан, иначе null.
9. ai_scam_score — число от 0 до 100 (0 = обычный честный пост, 30-59 = есть подозрительные моменты, 60-100 = явные признаки мошенничества: требование предоплаты/задатка до осмотра, фишинговые ссылки, нереально низкая цена за дорогую технику, перекуп/перегон на сомнительный сторонний сайт, крипто-обмен/лёгкий заработок, запрет на личную встречу).
10. ai_scam_reasons — список коротких объяснений на русском (пустой если рисков нет).

Отвечай СТРОГО валидным JSON без пояснений и без markdown:
{{
  "is_ad_relevant": true,
  "title": "...",
  "category": "electronics",
  "subcategory": "...",
  "price": 15000,
  "currency": "TRY",
  "is_negotiable": false,
  "is_free": false,
  "condition": "used",
  "city_area": "Коньяалты",
  "contact_username": null,
  "contact_phone": null,
  "ai_summary": "Краткое описание в 1 предложение",
  "ai_confidence": 0.9,
  "ai_scam_score": 0,
  "ai_scam_reasons": []
}}"""


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        pass
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            return None
    return None


def _normalize_ai_payload(data: Dict[str, Any], model_name: str, fallback_text: str) -> ListingAIResult:
    cat = str(data.get("category") or "other").strip().lower()
    if cat not in CATEGORY_IDS:
        cat = "other"

    currency = data.get("currency")
    if currency:
        currency = str(currency).upper().strip()
        if currency not in {"TRY", "USD", "EUR", "RUB"}:
            currency = None

    price = data.get("price")
    if price is not None:
        try:
            price = float(str(price).replace(" ", "").replace(",", "."))
            if price < 0:
                price = None
        except Exception:
            price = None

    is_free = bool(data.get("is_free")) or cat == "free" or price == 0
    if is_free and cat == "other":
        cat = "free"

    title = str(data.get("title") or "").strip()
    if not title:
        title = fallback_text.strip().splitlines()[0][:64] if fallback_text.strip() else "Объявление"

    contact_username = data.get("contact_username")
    if contact_username:
        contact_username = str(contact_username).strip().lstrip("@")
        if not contact_username:
            contact_username = None

    reasons = data.get("ai_scam_reasons") or []
    if isinstance(reasons, str):
        reasons = [reasons]
    reasons = [str(r).strip() for r in reasons if str(r).strip()][:6]

    try:
        scam_score = max(0, min(100, int(data.get("ai_scam_score") or 0)))
    except Exception:
        scam_score = 0

    try:
        conf = max(0.0, min(1.0, float(data.get("ai_confidence") or 0.7)))
    except Exception:
        conf = 0.7

    return ListingAIResult(
        is_ad_relevant=bool(data.get("is_ad_relevant", True)),
        title=title[:100],
        category=cat,
        subcategory=str(data["subcategory"]).strip()[:60] if data.get("subcategory") else None,
        price=None if is_free and (price is None or price == 0) else price,
        currency=currency,
        is_negotiable=bool(data.get("is_negotiable", False)),
        is_free=is_free,
        condition=str(data["condition"]).strip() if data.get("condition") in {"new", "used", "refurbished"} else None,
        city_area=str(data["city_area"]).strip()[:50] if data.get("city_area") else None,
        contact_username=contact_username,
        contact_phone=str(data["contact_phone"]).strip()[:30] if data.get("contact_phone") else None,
        ai_summary=str(data["ai_summary"]).strip()[:220] if data.get("ai_summary") else None,
        ai_confidence=conf,
        ai_scam_score=scam_score,
        ai_scam_reasons=reasons,
        ai_model=model_name,
    )


def heuristic_classify(text: str, author_username: Optional[str] = None) -> ListingAIResult:
    lower = text.lower()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    first_line = re.sub(r"[^\w\s\-,.+/()\"'№₽$€₺]", "", lines[0] if lines else "Объявление").strip()
    title = first_line[:68] if first_line else "Объявление"

    # Extract price + currency
    price: Optional[float] = None
    currency: Optional[str] = None
    price_patterns = [
        (r"(\d[\d\s.,]{0,12})\s*(?:tl|try|₺|лир[аы]?)\b", "TRY"),
        (r"(\d[\d\s.,]{0,12})\s*(?:usd|\$|долл\w*|бакс\w*)\b", "USD"),
        (r"\$\s*(\d[\d\s.,]{0,12})", "USD"),
        (r"(\d[\d\s.,]{0,12})\s*(?:eur|€|евро)\b", "EUR"),
        (r"€\s*(\d[\d\s.,]{0,12})", "EUR"),
        (r"(\d[\d\s.,]{0,12})\s*(?:rub|₽|руб\w*)\b", "RUB"),
    ]
    for pattern, curr in price_patterns:
        match = re.search(pattern, lower)
        if match:
            raw_num = match.group(1).replace(" ", "").replace(",", "")
            if raw_num.count(".") > 1:
                raw_num = raw_num.replace(".", "")
            try:
                val = float(raw_num)
                if 0 < val < 100_000_000:
                    price = val
                    currency = curr
                    break
            except Exception:
                continue

    is_free = any(kw in lower for kw in ["отдам даром", "бесплатно", "за спасибо", "дарю"])
    is_negotiable = any(kw in lower for kw in ["торг", "договорн"])

    # Category classification
    cat_keywords = [
        ("free", ["отдам даром", "бесплатно", "за шоколадку"]),
        ("electronics", ["iphone", "айфон", "samsung", "macbook", "макбук", "ноутбук", "телефон", "планшет", "ipad", "airpods", "наушник", "ps5", "playstation", "xbox", "монитор", "камер", "dyson"]),
        ("appliances", ["холодильник", "стиральн", "посудомоеч", "пылесос", "микроволнов", "кофемашин", "чайник", "блендер", "кондиционер", "утюг", "фен", "обогревател"]),
        ("furniture", ["диван", "кровать", "шкаф", "стол", "стул", "кресло", "матрас", "комод", "тумб", "ковер", "ковёр", "зеркало", "штор", "светильник", "икеа", "ikea", "полк"]),
        ("transport", ["авто", "машин", "скутер", "байк", "мопед", "мотоцикл", "vespa", "веспа", "bmw", "mercedes", "toyota", "honda", "yamaha", "самокат", "шины", "коляска авто"]),
        ("real_estate", ["квартир", "сдам", "аренда", "студи", "1+1", "2+1", "3+1", "комнат", "вилла", "дуплекс"]),
        ("kids", ["детск", "коляск", "автокресл", "кроватк", "игрушк", "подгузник", "lego", "лего", "самокат дет"]),
        ("sport", ["велосипед", "тренажер", "гантел", "лыж", "сноуборд", "палатк", "сапборд", "sup", "ракетк", "мяч", "йог"]),
        ("pets", ["кот ", "котен", "кошк", "собак", "щен", "клетк", "лоток", "когтеточ", "аквариум", "корм"]),
        ("services", ["услуг", "ремонт", "перевоз", "клининг", "уборк", "маникюр", "массаж", "репетитор", "переводчик", "трансфер", "сборка мебели"]),
        ("clothing", ["куртк", "пальто", "платье", "джинс", "кроссов", "ботинк", "туфл", "футболк", "сумк", "костюм", "zara", "nike", "adidas", "размер "]),
    ]
    category = "free" if is_free else "other"
    if not is_free:
        for cat_id, kws in cat_keywords:
            if any(kw in lower for kw in kws):
                category = cat_id
                break

    # Area extraction
    city_area = None
    for area in ANTALYA_AREAS:
        if area.lower() in lower:
            city_area = area
            break

    # Condition
    condition = None
    if any(kw in lower for kw in ["новый", "новая", "новое", "новые", "в упаковке", "не использовал", "запечатан"]):
        condition = "new"
    elif any(kw in lower for kw in ["б/у", "бу ", "в отличном состоянии", "в хорошем состоянии", "пользовались"]):
        condition = "used"

    # Contacts
    mention_match = re.search(r"@([a-zA-Z0-9_]{4,32})", text)
    contact_username = mention_match.group(1) if mention_match else author_username
    phone_match = re.search(r"(\+?\d[\d\s\-()]{8,17}\d)", text)
    contact_phone = phone_match.group(1).strip() if phone_match else None

    # Basic scam signals
    scam_score = 0
    scam_reasons: List[str] = []
    if any(kw in lower for kw in ["предоплат", "задаток до", "бронь по переводу", "перевод на карту перед"]):
        scam_score += 45
        scam_reasons.append("Упоминается предоплата или задаток до осмотра")
    if any(kw in lower for kw in ["без личной встречи", "только доставка", "оплата по ссылке", "авито доставк"]):
        scam_score += 35
        scam_reasons.append("Подозрительный способ оплаты/доставки без встречи")
    if any(kw in lower for kw in ["крипт", "usdt", "лёгкий заработок", "легкий заработок", "инвестиц"]):
        scam_score += 40
        scam_reasons.append("Подозрительная финансовая/крипто тематика")
    if re.search(r"https?://(?!t\.me/)", lower):
        scam_score += 20
        scam_reasons.append("Содержит внешнюю ссылку")
    if category == "electronics" and currency == "TRY" and price is not None and price < 2500 and any(x in lower for x in ["iphone", "айфон", "macbook", "ps5"]):
        scam_score += 45
        scam_reasons.append("Подозрительно низкая цена для дорогой электроники")

    summary = lines[0][:140] if lines else title
    return ListingAIResult(
        is_ad_relevant=True,
        title=title,
        category=category,
        price=None if is_free else price,
        currency=currency,
        is_negotiable=is_negotiable,
        is_free=is_free,
        condition=condition,
        city_area=city_area,
        contact_username=contact_username,
        contact_phone=contact_phone,
        ai_summary=summary,
        ai_confidence=0.62,
        ai_scam_score=min(100, scam_score),
        ai_scam_reasons=scam_reasons,
        ai_model="heuristic-fallback",
    )


async def _call_gemini(text: str) -> Optional[ListingAIResult]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.ai_model}:generateContent"
    headers = {"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"}
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": f"{SYSTEM_PROMPT}\n\nТекст объявления:\n{text[:3500]}"}],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 600,
        },
    }
    async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    candidates = data.get("candidates") or []
    if not candidates:
        return None
    parts = candidates[0].get("content", {}).get("parts") or []
    raw_text = "".join(p.get("text", "") for p in parts)
    parsed = _extract_json(raw_text)
    if not parsed:
        logger.warning("Failed to parse JSON from Gemini/Gemma response: %s", raw_text[:200])
        return None
    return _normalize_ai_payload(parsed, settings.ai_model, text)


async def _call_openai_compat(text: str) -> Optional[ListingAIResult]:
    base = settings.openai_base_url.rstrip("/")
    url = f"{base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.ai_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Текст объявления:\n{text[:3500]}"},
        ],
        "max_tokens": 600,
    }
    async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        return None
    raw_text = choices[0].get("message", {}).get("content") or ""
    parsed = _extract_json(raw_text)
    if not parsed:
        logger.warning("Failed to parse JSON from OpenAI-compat response: %s", raw_text[:200])
        return None
    return _normalize_ai_payload(parsed, settings.ai_model, text)


def resolve_ai_provider() -> str:
    provider = (settings.ai_provider or "auto").lower().strip()
    if provider == "auto":
        if settings.gemini_api_key:
            return "gemini"
        if settings.openai_api_key:
            return "openai"
        return "heuristic"
    return provider


async def classify_listing_text(text: str, author_username: Optional[str] = None) -> ListingAIResult:
    if not text or not text.strip():
        return heuristic_classify(text or "Без текста", author_username)

    provider = resolve_ai_provider()
    if provider == "gemini" and settings.gemini_api_key:
        for attempt in range(max(1, settings.ai_max_retries)):
            try:
                result = await _call_gemini(text)
                if result:
                    if not result.contact_username and author_username:
                        result.contact_username = author_username
                    return result
            except Exception as exc:
                logger.warning("Gemini/Gemma call failed (attempt %d): %s", attempt + 1, exc)

    if provider == "openai" and settings.openai_api_key:
        for attempt in range(max(1, settings.ai_max_retries)):
            try:
                result = await _call_openai_compat(text)
                if result:
                    if not result.contact_username and author_username:
                        result.contact_username = author_username
                    return result
            except Exception as exc:
                logger.warning("OpenAI-compat call failed (attempt %d): %s", attempt + 1, exc)

    return heuristic_classify(text, author_username)
