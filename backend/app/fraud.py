import hashlib
import json
import logging
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .config import settings
from .database import parse_json_field, utc_now_iso

logger = logging.getLogger(__name__)


def normalize_text_hash(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:24]


def make_seller_key(
    telegram_user_id: Optional[int],
    username: Optional[str],
    display_name: Optional[str] = None,
) -> str:
    if telegram_user_id:
        return f"uid:{telegram_user_id}"
    if username:
        return f"un:{username.strip().lstrip('@').lower()}"
    if display_name:
        digest = hashlib.sha1(display_name.strip().lower().encode("utf-8")).hexdigest()[:12]
        return f"nm:{digest}"
    return "unknown:channel"


def risk_level_from_score(score: int) -> str:
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    return "low"


def record_seller_observation(
    conn: sqlite3.Connection,
    seller_key: str,
    telegram_user_id: Optional[int],
    username: Optional[str],
    display_name: Optional[str],
    phone_hint: Optional[str],
    observed_at: Optional[str] = None,
    source: str = "observer",
) -> Tuple[int, int]:
    """
    Upserts seller and appends a seller_history snapshot whenever username or display_name
    changes (or on first observation). Returns (username_changes_180d, name_changes_180d).
    """
    now_iso = observed_at or utc_now_iso()
    clean_username = username.strip().lstrip("@") if username else None
    clean_name = display_name.strip() if display_name else None

    row = conn.execute(
        "SELECT * FROM sellers WHERE seller_key = ?", (seller_key,)
    ).fetchone()

    if row is None:
        phones = [phone_hint] if phone_hint else []
        conn.execute(
            """
            INSERT INTO sellers (
                seller_key, telegram_user_id, username, display_name,
                phone_hints, first_seen_at, last_seen_at, posts_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                seller_key,
                telegram_user_id,
                clean_username,
                clean_name,
                json.dumps(phones, ensure_ascii=False),
                now_iso,
                now_iso,
            ),
        )
        conn.execute(
            """
            INSERT INTO seller_history (seller_key, telegram_user_id, username, display_name, source, observed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (seller_key, telegram_user_id, clean_username, clean_name, source, now_iso),
        )
    else:
        phones = parse_json_field(row["phone_hints"], [])
        if phone_hint and phone_hint not in phones:
            phones.append(phone_hint)

        prev_username = (row["username"] or "").lower()
        prev_name = (row["display_name"] or "").strip()
        new_username_lc = (clean_username or "").lower()
        new_name = clean_name or ""

        changed = False
        if clean_username and prev_username and new_username_lc != prev_username:
            changed = True
        if clean_name and prev_name and new_name != prev_name:
            changed = True
        if (clean_username and not prev_username) or (clean_name and not prev_name):
            changed = True

        if changed:
            conn.execute(
                """
                INSERT INTO seller_history (seller_key, telegram_user_id, username, display_name, source, observed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    seller_key,
                    telegram_user_id or row["telegram_user_id"],
                    clean_username or row["username"],
                    clean_name or row["display_name"],
                    source,
                    now_iso,
                ),
            )

        conn.execute(
            """
            UPDATE sellers
            SET telegram_user_id = COALESCE(?, telegram_user_id),
                username = COALESCE(?, username),
                display_name = COALESCE(?, display_name),
                phone_hints = ?,
                last_seen_at = ?,
                posts_count = posts_count + 1
            WHERE seller_key = ?
            """,
            (
                telegram_user_id,
                clean_username,
                clean_name,
                json.dumps(phones[:10], ensure_ascii=False),
                now_iso,
                seller_key,
            ),
        )

    username_changes, name_changes = count_changes_in_window(
        conn, seller_key, settings.username_change_window_days
    )
    conn.execute(
        """
        UPDATE sellers
        SET username_changes_180d = ?, name_changes_180d = ?
        WHERE seller_key = ?
        """,
        (username_changes, name_changes, seller_key),
    )
    return username_changes, name_changes


def count_changes_in_window(
    conn: sqlite3.Connection, seller_key: str, window_days: int = 180
) -> Tuple[int, int]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    rows = conn.execute(
        """
        SELECT username, display_name, observed_at
        FROM seller_history
        WHERE seller_key = ? AND observed_at >= ?
        ORDER BY observed_at ASC, id ASC
        """,
        (seller_key, cutoff),
    ).fetchall()

    distinct_usernames: List[str] = []
    distinct_names: List[str] = []
    for r in rows:
        un = (r["username"] or "").strip().lower()
        nm = (r["display_name"] or "").strip()
        if un and (not distinct_usernames or distinct_usernames[-1] != un):
            distinct_usernames.append(un)
        if nm and (not distinct_names or distinct_names[-1] != nm):
            distinct_names.append(nm)

    username_changes = max(0, len(set(distinct_usernames)) - 1)
    name_changes = max(0, len(set(distinct_names)) - 1)
    return username_changes, name_changes


async def check_external_reputation(
    telegram_user_id: Optional[int], username: Optional[str]
) -> Optional[Dict[str, Any]]:
    """
    Optional pluggable webhook for external username-history providers.
    Disabled unless FRAUD_WEBHOOK_URL is configured.
    """
    if not settings.fraud_webhook_url:
        return None
    try:
        headers = {}
        if settings.fraud_webhook_token:
            headers["Authorization"] = f"Bearer {settings.fraud_webhook_token}"
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                settings.fraud_webhook_url,
                headers=headers,
                json={"telegram_user_id": telegram_user_id, "username": username},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        logger.warning("External fraud webhook check failed: %s", exc)
        return None


def evaluate_fraud_risk(
    conn: sqlite3.Connection,
    seller_key: str,
    text_hash: str,
    contact_phone: Optional[str],
    ai_scam_score: int,
    ai_scam_reasons: List[str],
    username_changes_180d: int,
    name_changes_180d: int,
    external_check: Optional[Dict[str, Any]] = None,
) -> Tuple[int, str, List[Dict[str, str]]]:
    flags: List[Dict[str, str]] = []
    score = 0

    # 1. Username / display name changes over the last 6 months (180 days)
    if username_changes_180d >= 2:
        score += 45
        flags.append(
            {
                "code": "username_changes_frequent",
                "severity": "high",
                "label": f"Смена ника {username_changes_180d}× за 6 мес.",
            }
        )
    elif username_changes_180d == 1:
        score += 20
        flags.append(
            {
                "code": "username_change_recent",
                "severity": "medium",
                "label": "Менял @username за последние 6 мес.",
            }
        )

    if name_changes_180d >= 2:
        score += 25
        flags.append(
            {
                "code": "name_changes_frequent",
                "severity": "medium",
                "label": f"Смена имени {name_changes_180d}× за 6 мес.",
            }
        )

    # 2. Duplicate text posted by a different seller
    dup_row = conn.execute(
        """
        SELECT COUNT(DISTINCT seller_key) AS sellers_cnt
        FROM listings
        WHERE text_hash = ? AND seller_key IS NOT NULL AND seller_key != ?
        """,
        (text_hash, seller_key),
    ).fetchone()
    if dup_row and dup_row["sellers_cnt"] > 0:
        score += 35
        flags.append(
            {
                "code": "duplicate_cross_account",
                "severity": "high",
                "label": "Дубль текста с другого аккаунта",
            }
        )

    # 3. Same phone reused across different sellers
    if contact_phone:
        digits = re.sub(r"\D", "", contact_phone)
        if len(digits) >= 9:
            phone_rows = conn.execute(
                "SELECT seller_key, phone_hints FROM sellers WHERE seller_key != ?",
                (seller_key,),
            ).fetchall()
            for pr in phone_rows:
                hints = parse_json_field(pr["phone_hints"], [])
                if any(re.sub(r"\D", "", h) == digits for h in hints):
                    score += 30
                    flags.append(
                        {
                            "code": "phone_reused",
                            "severity": "high",
                            "label": "Телефон использовался в другом аккаунте",
                        }
                    )
                    break

    # 4. Burst posting (> 6 posts in last 24h)
    since_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    burst_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM listings WHERE seller_key = ? AND posted_at >= ?",
        (seller_key, since_24h),
    ).fetchone()
    if burst_row and burst_row["cnt"] >= 6:
        score += 15
        flags.append(
            {
                "code": "posting_burst",
                "severity": "low",
                "label": f"Активный постинг ({burst_row['cnt']} за 24 ч.)",
            }
        )

    # 5. External reputation provider signal
    if external_check:
        ext_changes = int(external_check.get("username_changes_180d") or 0)
        if ext_changes >= 2:
            score += 35
            flags.append(
                {
                    "code": "external_username_changes",
                    "severity": "high",
                    "label": f"Внешняя проверка: {ext_changes} смен ника за 6 мес.",
                }
            )
        if external_check.get("is_flagged"):
            score += 40
            flags.append(
                {
                    "code": "external_blacklist",
                    "severity": "high",
                    "label": str(external_check.get("reason") or "Отмечен внешней базой"),
                }
            )

    # 6. Gemma 4 31B content scam score
    if ai_scam_score > 0:
        score = min(100, score + round(ai_scam_score * 0.7))
        for reason in ai_scam_reasons[:3]:
            flags.append(
                {
                    "code": "ai_scam_signal",
                    "severity": "high" if ai_scam_score >= 60 else "medium",
                    "label": reason,
                }
            )

    score = max(0, min(100, score))
    level = risk_level_from_score(score)

    # Update seller rolling risk (take max with existing seller score slightly decayed)
    conn.execute(
        """
        UPDATE sellers
        SET risk_score = MAX(COALESCE(risk_score, 0), ?),
            risk_level = CASE
                WHEN MAX(COALESCE(risk_score, 0), ?) >= 60 THEN 'high'
                WHEN MAX(COALESCE(risk_score, 0), ?) >= 30 THEN 'medium'
                ELSE 'low'
            END,
            risk_flags = ?
        WHERE seller_key = ?
        """,
        (score, score, score, json.dumps(flags, ensure_ascii=False), seller_key),
    )

    return score, level, flags
