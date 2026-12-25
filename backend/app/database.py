import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from .config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    settings.ensure_dirs()
    conn = sqlite3.connect(settings.db_path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sellers (
                seller_key TEXT PRIMARY KEY,
                telegram_user_id INTEGER,
                username TEXT,
                display_name TEXT,
                phone_hints TEXT DEFAULT '[]',
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                posts_count INTEGER DEFAULT 0,
                username_changes_180d INTEGER DEFAULT 0,
                name_changes_180d INTEGER DEFAULT 0,
                risk_score INTEGER DEFAULT 0,
                risk_level TEXT DEFAULT 'low',
                risk_flags TEXT DEFAULT '[]',
                external_check_json TEXT,
                external_checked_at TEXT
            );

            CREATE TABLE IF NOT EXISTS seller_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_key TEXT NOT NULL,
                telegram_user_id INTEGER,
                username TEXT,
                display_name TEXT,
                source TEXT NOT NULL DEFAULT 'observer',
                observed_at TEXT NOT NULL,
                FOREIGN KEY (seller_key) REFERENCES sellers (seller_key) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_seller_history_key
                ON seller_history (seller_key, observed_at DESC);

            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                grouped_id TEXT,
                telegram_url TEXT,
                seller_key TEXT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'other',
                subcategory TEXT,
                price REAL,
                currency TEXT,
                is_negotiable INTEGER DEFAULT 0,
                is_free INTEGER DEFAULT 0,
                condition TEXT,
                city_area TEXT,
                contact_username TEXT,
                contact_phone TEXT,
                photos TEXT DEFAULT '[]',
                ai_confidence REAL DEFAULT 0.0,
                ai_model TEXT,
                ai_summary TEXT,
                ai_scam_score INTEGER DEFAULT 0,
                ai_scam_reasons TEXT DEFAULT '[]',
                risk_score INTEGER DEFAULT 0,
                risk_level TEXT DEFAULT 'low',
                risk_flags TEXT DEFAULT '[]',
                is_ad_relevant INTEGER DEFAULT 1,
                text_hash TEXT,
                posted_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (channel, message_id),
                FOREIGN KEY (seller_key) REFERENCES sellers (seller_key) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_listings_category ON listings (category);
            CREATE INDEX IF NOT EXISTS idx_listings_posted ON listings (posted_at DESC);
            CREATE INDEX IF NOT EXISTS idx_listings_risk ON listings (risk_score);
            CREATE INDEX IF NOT EXISTS idx_listings_hash ON listings (text_hash);

            CREATE TABLE IF NOT EXISTS sync_state (
                channel TEXT PRIMARY KEY,
                last_message_id INTEGER DEFAULT 0,
                last_sync_at TEXT,
                last_status TEXT,
                last_error TEXT,
                total_synced INTEGER DEFAULT 0
            );
            """
        )


def parse_json_field(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return default


def serialize_listing(row: sqlite3.Row, seller_row: Optional[sqlite3.Row] = None) -> Dict[str, Any]:
    data = dict(row)
    data["photos"] = parse_json_field(data.get("photos"), [])
    data["ai_scam_reasons"] = parse_json_field(data.get("ai_scam_reasons"), [])
    data["risk_flags"] = parse_json_field(data.get("risk_flags"), [])
    data["is_negotiable"] = bool(data.get("is_negotiable"))
    data["is_free"] = bool(data.get("is_free"))
    data["is_ad_relevant"] = bool(data.get("is_ad_relevant"))
    if seller_row is not None:
        data["seller"] = serialize_seller(seller_row)
    return data


def serialize_seller(row: sqlite3.Row, history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    data = dict(row)
    data["phone_hints"] = parse_json_field(data.get("phone_hints"), [])
    data["risk_flags"] = parse_json_field(data.get("risk_flags"), [])
    data["external_check"] = parse_json_field(data.get("external_check_json"), None)
    data.pop("external_check_json", None)
    if history is not None:
        data["history"] = history
    return data
