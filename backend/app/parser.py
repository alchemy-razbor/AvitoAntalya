import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import httpx
from bs4 import BeautifulSoup

from .ai import classify_listing_text
from .config import settings
from .database import db_session, utc_now_iso
from .fraud import (
    check_external_reputation,
    evaluate_fraud_risk,
    make_seller_key,
    normalize_text_hash,
    record_seller_observation,
)

logger = logging.getLogger(__name__)


@dataclass
class RawTelegramPost:
    channel: str
    message_id: int
    text: str
    posted_at: str
    telegram_url: str
    grouped_id: Optional[str] = None
    author_user_id: Optional[int] = None
    author_username: Optional[str] = None
    author_display_name: Optional[str] = None
    photo_urls: List[str] = field(default_factory=list)
    local_photos: List[str] = field(default_factory=list)


def _extract_mentions_and_name(text: str) -> Optional[str]:
    match = re.search(r"@([a-zA-Z0-9_]{4,32})", text or "")
    if match:
        candidate = match.group(1)
        if candidate.lower() != settings.telegram_channel.lower():
            return candidate
    return None


async def fetch_public_channel_posts(channel: str, limit: int = 40) -> List[RawTelegramPost]:
    """
    Scrapes the public web preview https://t.me/s/{channel}.
    Works without Telegram API keys for public channels (doesn't expose numeric user_id for anonymous channel posts,
    so contacts are extracted from @mentions inside text).
    """
    posts: List[RawTelegramPost] = []
    before_id: Optional[int] = None
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; AntalyaBaraholkaBot/1.0)",
        "Accept-Language": "ru,en;q=0.8",
    }

    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
        pages = 0
        while len(posts) < limit and pages < 6:
            pages += 1
            url = f"https://t.me/s/{channel}"
            if before_id:
                url += f"?before={before_id}"
            resp = await client.get(url)
            if resp.status_code != 200:
                logger.warning("Public channel fetch returned %s for %s", resp.status_code, url)
                break

            soup = BeautifulSoup(resp.text, "lxml")
            wraps = soup.select(".tgme_widget_message_wrap")
            if not wraps:
                break

            page_ids: List[int] = []
            for wrap in wraps:
                msg_el = wrap.select_one(".tgme_widget_message")
                if not msg_el:
                    continue
                data_post = msg_el.get("data-post", "")
                if "/" not in data_post:
                    continue
                try:
                    msg_id = int(data_post.split("/")[-1])
                except ValueError:
                    continue
                page_ids.append(msg_id)

                text_el = wrap.select_one(".tgme_widget_message_text")
                text = text_el.get_text("\n", strip=True) if text_el else ""
                if not text and not wrap.select(".tgme_widget_message_photo_wrap"):
                    continue

                time_el = wrap.select_one("time[datetime]")
                posted_at = (
                    time_el["datetime"]
                    if time_el and time_el.get("datetime")
                    else utc_now_iso()
                )

                photo_urls: List[str] = []
                for photo_el in wrap.select(".tgme_widget_message_photo_wrap"):
                    style = photo_el.get("style", "")
                    m = re.search(r"url\(['\"]?(https?://[^'\")]+)['\"]?\)", style)
                    if m:
                        photo_urls.append(m.group(1))

                author_el = wrap.select_one(".tgme_widget_message_from_author")
                author_display_name = author_el.get_text(strip=True) if author_el else None
                author_username = _extract_mentions_and_name(text)

                posts.append(
                    RawTelegramPost(
                        channel=channel,
                        message_id=msg_id,
                        text=text or "Фото без описания",
                        posted_at=posted_at,
                        telegram_url=f"https://t.me/{channel}/{msg_id}",
                        author_username=author_username,
                        author_display_name=author_display_name,
                        photo_urls=photo_urls,
                    )
                )

            if not page_ids:
                break
            min_id = min(page_ids)
            if before_id is not None and min_id >= before_id:
                break
            before_id = min_id

    # Deduplicate by message_id and sort newest first
    unique: Dict[int, RawTelegramPost] = {p.message_id: p for p in posts}
    sorted_posts = sorted(unique.values(), key=lambda x: x.message_id, reverse=True)
    return sorted_posts[:limit]


async def fetch_telethon_posts(channel: str, limit: int = 80, min_id: int = 0) -> List[RawTelegramPost]:
    """
    Uses Telethon MTProto userbot when TELEGRAM_API_ID and TELEGRAM_API_HASH are configured.
    Provides real Telegram numeric user_id for reliable 6-month username-change tracking and downloads media locally.
    """
    from telethon import TelegramClient  # imported lazily

    settings.ensure_dirs()
    client = TelegramClient(
        settings.telegram_session_name,
        settings.telegram_api_id,
        settings.telegram_api_hash,
    )
    posts: List[RawTelegramPost] = []
    grouped_map: Dict[int, RawTelegramPost] = {}

    await client.start()
    try:
        entity = await client.get_entity(channel)
        async for msg in client.iter_messages(entity, limit=limit, min_id=min_id):
            text = (msg.message or "").strip()
            local_photos: List[str] = []

            if msg.photo:
                filename = f"{channel}_{msg.id}.jpg"
                target_path = Path(settings.media_dir) / filename
                if not target_path.exists():
                    try:
                        await client.download_media(msg.photo, file=str(target_path))
                    except Exception as exc:
                        logger.warning("Failed to download photo for msg %s: %s", msg.id, exc)
                if target_path.exists():
                    local_photos.append(f"/api/media/{filename}")

            if msg.grouped_id and msg.grouped_id in grouped_map:
                existing = grouped_map[msg.grouped_id]
                existing.local_photos.extend(local_photos)
                if text and len(text) > len(existing.text):
                    existing.text = text
                continue

            if not text and not local_photos:
                continue

            sender = await msg.get_sender()
            author_user_id = getattr(sender, "id", None)
            author_username = getattr(sender, "username", None)
            first_name = getattr(sender, "first_name", None) or ""
            last_name = getattr(sender, "last_name", None) or ""
            author_display_name = f"{first_name} {last_name}".strip() or getattr(sender, "title", None)

            if not author_username and text:
                author_username = _extract_mentions_and_name(text)

            posted_at = (
                msg.date.astimezone(timezone.utc).isoformat()
                if msg.date
                else utc_now_iso()
            )
            raw_post = RawTelegramPost(
                channel=channel,
                message_id=msg.id,
                grouped_id=str(msg.grouped_id) if msg.grouped_id else None,
                text=text or "Фото без описания",
                posted_at=posted_at,
                telegram_url=f"https://t.me/{channel}/{msg.id}",
                author_user_id=author_user_id,
                author_username=author_username,
                author_display_name=author_display_name,
                local_photos=local_photos,
            )
            posts.append(raw_post)
            if msg.grouped_id:
                grouped_map[msg.grouped_id] = raw_post
    finally:
        await client.disconnect()

    return posts


def resolve_parser_mode() -> str:
    mode = (settings.parser_mode or "auto").lower().strip()
    if mode == "auto":
        if settings.telegram_api_id and settings.telegram_api_hash:
            return "telethon"
        return "web"
    return mode


async def _cache_remote_photo(url: str, channel: str, msg_id: int, idx: int) -> Optional[str]:
    try:
        ext = "jpg"
        if ".png" in url.lower():
            ext = "png"
        elif ".webp" in url.lower():
            ext = "webp"
        digest = hashlib.md5(url.encode("utf-8")).hexdigest()[:6]
        filename = f"{channel}_{msg_id}_{idx}_{digest}.{ext}"
        target = Path(settings.media_dir) / filename
        if target.exists():
            return f"/api/media/{filename}"
        async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image"):
                target.write_bytes(resp.content)
                return f"/api/media/{filename}"
    except Exception:
        pass
    return None


async def process_and_save_post(post: RawTelegramPost) -> bool:
    """
    Classifies a post via Gemma 4 31B (or heuristic fallback), records seller snapshot,
    evaluates anti-fraud risk, and persists to SQLite. Returns True if newly inserted.
    """
    if not post.local_photos and not post.photo_urls:
        return False
    cleaned_text = (post.text or "").strip()
    if not cleaned_text or cleaned_text.lower() == "фото без описания":
        return False

    with db_session() as conn:
        exists = conn.execute(
            "SELECT id FROM listings WHERE channel = ? AND message_id = ?",
            (post.channel, post.message_id),
        ).fetchone()
        if exists:
            return False

    ai_result = await classify_listing_text(post.text, post.author_username)
    now_iso = utc_now_iso()

    contact_username = ai_result.contact_username or post.author_username
    seller_key = make_seller_key(
        post.author_user_id,
        contact_username,
        post.author_display_name,
    )

    # Combine photos (prefer local cached files, fallback to remote URLs)
    photos: List[str] = list(post.local_photos)
    for idx, url in enumerate(post.photo_urls[:5]):
        cached = await _cache_remote_photo(url, post.channel, post.message_id, idx)
        photos.append(cached or url)

    external_check = await check_external_reputation(post.author_user_id, contact_username)
    text_hash = normalize_text_hash(post.text)

    with db_session() as conn:
        username_changes, name_changes = record_seller_observation(
            conn=conn,
            seller_key=seller_key,
            telegram_user_id=post.author_user_id,
            username=contact_username,
            display_name=post.author_display_name or (f"@{contact_username}" if contact_username else None),
            phone_hint=ai_result.contact_phone,
            observed_at=post.posted_at or now_iso,
            source="telethon" if post.author_user_id else "web_preview",
        )

        if external_check:
            conn.execute(
                "UPDATE sellers SET external_check_json = ?, external_checked_at = ? WHERE seller_key = ?",
                (json.dumps(external_check, ensure_ascii=False), now_iso, seller_key),
            )

        risk_score, risk_level, risk_flags = evaluate_fraud_risk(
            conn=conn,
            seller_key=seller_key,
            text_hash=text_hash,
            contact_phone=ai_result.contact_phone,
            ai_scam_score=ai_result.ai_scam_score,
            ai_scam_reasons=ai_result.ai_scam_reasons,
            username_changes_180d=username_changes,
            name_changes_180d=name_changes,
            external_check=external_check,
        )

        conn.execute(
            """
            INSERT OR IGNORE INTO listings (
                channel, message_id, grouped_id, telegram_url, seller_key,
                title, description, raw_text, category, subcategory,
                price, currency, is_negotiable, is_free, condition, city_area,
                contact_username, contact_phone, photos,
                ai_confidence, ai_model, ai_summary, ai_scam_score, ai_scam_reasons,
                risk_score, risk_level, risk_flags, is_ad_relevant, text_hash,
                posted_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                post.channel,
                post.message_id,
                post.grouped_id,
                post.telegram_url,
                seller_key,
                ai_result.title,
                post.text,
                post.text,
                ai_result.category,
                ai_result.subcategory,
                ai_result.price,
                ai_result.currency,
                1 if ai_result.is_negotiable else 0,
                1 if ai_result.is_free else 0,
                ai_result.condition,
                ai_result.city_area,
                contact_username,
                ai_result.contact_phone,
                json.dumps(photos, ensure_ascii=False),
                ai_result.ai_confidence,
                ai_result.ai_model,
                ai_result.ai_summary,
                ai_result.ai_scam_score,
                json.dumps(ai_result.ai_scam_reasons, ensure_ascii=False),
                risk_score,
                risk_level,
                json.dumps(risk_flags, ensure_ascii=False),
                1 if ai_result.is_ad_relevant else 0,
                text_hash,
                post.posted_at or now_iso,
                now_iso,
                now_iso,
            ),
        )
    return True


async def sync_channel(limit: Optional[int] = None) -> Dict[str, object]:
    channel = settings.telegram_channel.strip().lstrip("@")
    mode = resolve_parser_mode()
    fetch_limit = limit or settings.backfill_limit

    with db_session() as conn:
        state = conn.execute(
            "SELECT * FROM sync_state WHERE channel = ?", (channel,)
        ).fetchone()
        last_msg_id = int(state["last_message_id"]) if state else 0

    try:
        if mode == "demo":
            return {"status": "skipped", "mode": "demo", "inserted": 0, "fetched": 0}
        if mode == "telethon":
            posts = await fetch_telethon_posts(channel, limit=fetch_limit, min_id=last_msg_id)
        else:
            posts = await fetch_public_channel_posts(channel, limit=fetch_limit)

        inserted = 0
        max_id = last_msg_id
        for post in posts:
            max_id = max(max_id, post.message_id)
            if await process_and_save_post(post):
                inserted += 1

        now_iso = utc_now_iso()
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO sync_state (channel, last_message_id, last_sync_at, last_status, last_error, total_synced)
                VALUES (?, ?, ?, 'ok', NULL, ?)
                ON CONFLICT(channel) DO UPDATE SET
                    last_message_id = MAX(last_message_id, excluded.last_message_id),
                    last_sync_at = excluded.last_sync_at,
                    last_status = 'ok',
                    last_error = NULL,
                    total_synced = total_synced + excluded.total_synced
                """,
                (channel, max_id, now_iso, inserted),
            )

        return {
            "status": "ok",
            "mode": mode,
            "channel": channel,
            "fetched": len(posts),
            "inserted": inserted,
            "synced_at": now_iso,
        }
    except Exception as exc:
        logger.exception("Channel sync failed: %s", exc)
        now_iso = utc_now_iso()
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO sync_state (channel, last_message_id, last_sync_at, last_status, last_error, total_synced)
                VALUES (?, ?, ?, 'error', ?, 0)
                ON CONFLICT(channel) DO UPDATE SET
                    last_sync_at = excluded.last_sync_at,
                    last_status = 'error',
                    last_error = excluded.last_error
                """,
                (channel, last_msg_id, now_iso, str(exc)[:400]),
            )
        return {"status": "error", "mode": mode, "error": str(exc)}
