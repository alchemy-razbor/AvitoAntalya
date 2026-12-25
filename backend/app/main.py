import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .ai import resolve_ai_provider
from .categories import ANTALYA_AREAS, CATEGORIES, CURRENCIES
from .config import settings
from .database import db_session, init_db, serialize_listing, serialize_seller
from .parser import resolve_parser_mode, sync_channel
from .publisher import publish_snapshot_to_github
from .seed import seed_demo_data_if_empty

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_sync_task: Optional[asyncio.Task] = None


async def _background_sync_loop() -> None:
    await asyncio.sleep(5)
    while True:
        try:
            logger.info("Running background channel sync for @%s", settings.telegram_channel)
            result = await sync_channel()
            logger.info("Sync result: %s", result)
            if (
                settings.github_publish_on_sync
                and settings.github_token
                and result.get("status") == "ok"
                and int(result.get("inserted") or 0) > 0
            ):
                pub_result = await asyncio.to_thread(publish_snapshot_to_github, False)
                logger.info("GitHub publish result: %s", pub_result)
        except Exception as exc:
            logger.exception("Background sync error: %s", exc)
        await asyncio.sleep(max(60, settings.sync_interval_seconds))


async def _configure_telegram_menu_button() -> None:
    if not settings.telegram_bot_token or not settings.mini_app_url:
        return
    try:
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/setChatMenuButton"
        payload = {
            "menu_button": {
                "type": "web_app",
                "text": "Барахолка",
                "web_app": {"url": settings.mini_app_url},
            }
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                logger.info("Telegram Mini App menu button configured -> %s", settings.mini_app_url)
            else:
                logger.warning("Failed to set menu button: %s", resp.text)
    except Exception as exc:
        logger.warning("Could not configure Telegram menu button: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    init_db()
    if settings.seed_demo_if_empty:
        seeded = seed_demo_data_if_empty()
        if seeded:
            logger.info("Seeded %d demo listings into SQLite", seeded)
    await _configure_telegram_menu_button()

    global _sync_task
    if settings.enable_background_sync and resolve_parser_mode() != "demo":
        _sync_task = asyncio.create_task(_background_sync_loop())
    try:
        yield
    finally:
        if _sync_task:
            _sync_task.cancel()
            try:
                await _sync_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "channel": settings.telegram_channel,
        "parser_mode": resolve_parser_mode(),
        "ai_provider": resolve_ai_provider(),
        "ai_model": settings.ai_model,
    }


@app.get("/api/categories")
def get_categories() -> Dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS cnt FROM listings WHERE is_ad_relevant = 1 GROUP BY category"
        ).fetchall()
        counts = {r["category"]: r["cnt"] for r in rows}

    enriched = [{**c, "count": counts.get(c["id"], 0)} for c in CATEGORIES]
    return {
        "categories": enriched,
        "areas": ANTALYA_AREAS,
        "currencies": CURRENCIES,
    }


@app.get("/api/stats")
def get_stats() -> Dict[str, Any]:
    with db_session() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS cnt FROM listings WHERE is_ad_relevant = 1"
        ).fetchone()["cnt"]
        high_risk = conn.execute(
            "SELECT COUNT(*) AS cnt FROM listings WHERE is_ad_relevant = 1 AND risk_level = 'high'"
        ).fetchone()["cnt"]
        medium_risk = conn.execute(
            "SELECT COUNT(*) AS cnt FROM listings WHERE is_ad_relevant = 1 AND risk_level = 'medium'"
        ).fetchone()["cnt"]
        sellers_total = conn.execute("SELECT COUNT(*) AS cnt FROM sellers").fetchone()["cnt"]
        sellers_changed = conn.execute(
            "SELECT COUNT(*) AS cnt FROM sellers WHERE username_changes_180d > 0"
        ).fetchone()["cnt"]
        sync_row = conn.execute(
            "SELECT * FROM sync_state WHERE channel = ?", (settings.telegram_channel,)
        ).fetchone()

    return {
        "channel": settings.telegram_channel,
        "total_listings": total,
        "high_risk_listings": high_risk,
        "medium_risk_listings": medium_risk,
        "sellers_total": sellers_total,
        "sellers_with_username_changes": sellers_changed,
        "ai_provider": resolve_ai_provider(),
        "ai_model": settings.ai_model,
        "parser_mode": resolve_parser_mode(),
        "sync": dict(sync_row) if sync_row else None,
    }


@app.get("/api/listings")
def list_listings(
    q: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    city_area: Optional[str] = Query(default=None),
    currency: Optional[str] = Query(default=None),
    min_price: Optional[float] = Query(default=None),
    max_price: Optional[float] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    hide_high_risk: bool = Query(default=False),
    only_with_photo: bool = Query(default=False),
    sort: str = Query(default="newest"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    clauses: List[str] = ["l.is_ad_relevant = 1"]
    params: List[Any] = []

    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(l.title LIKE ? OR l.description LIKE ? OR l.subcategory LIKE ? OR l.city_area LIKE ?)")
        params.extend([like, like, like, like])

    if category and category != "all":
        clauses.append("l.category = ?")
        params.append(category)

    if city_area and city_area != "all":
        clauses.append("l.city_area = ?")
        params.append(city_area)

    if currency and currency != "all":
        clauses.append("l.currency = ?")
        params.append(currency.upper())

    if min_price is not None:
        clauses.append("l.price >= ?")
        params.append(min_price)

    if max_price is not None:
        clauses.append("l.price <= ?")
        params.append(max_price)

    if risk_level in {"low", "medium", "high"}:
        clauses.append("l.risk_level = ?")
        params.append(risk_level)

    if hide_high_risk:
        clauses.append("l.risk_level != 'high'")

    if only_with_photo:
        clauses.append("l.photos IS NOT NULL AND l.photos != '[]'")

    order_map = {
        "newest": "l.posted_at DESC",
        "price_asc": "CASE WHEN l.price IS NULL THEN 1 ELSE 0 END, l.price ASC, l.posted_at DESC",
        "price_desc": "CASE WHEN l.price IS NULL THEN 1 ELSE 0 END, l.price DESC, l.posted_at DESC",
        "risk_desc": "l.risk_score DESC, l.posted_at DESC",
        "risk_asc": "l.risk_score ASC, l.posted_at DESC",
    }
    order_sql = order_map.get(sort, "l.posted_at DESC")
    where_sql = " AND ".join(clauses)

    with db_session() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM listings l WHERE {where_sql}",
            params,
        ).fetchone()["cnt"]

        rows = conn.execute(
            f"""
            SELECT l.*
            FROM listings l
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

        seller_keys = list({r["seller_key"] for r in rows if r["seller_key"]})
        sellers_map: Dict[str, Any] = {}
        if seller_keys:
            placeholders = ",".join("?" for _ in seller_keys)
            s_rows = conn.execute(
                f"SELECT * FROM sellers WHERE seller_key IN ({placeholders})",
                seller_keys,
            ).fetchall()
            sellers_map = {sr["seller_key"]: sr for sr in s_rows}

    items = [serialize_listing(r, sellers_map.get(r["seller_key"])) for r in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@app.get("/api/listings/{listing_id}")
def get_listing_detail(listing_id: int) -> Dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found")

        seller_data = None
        if row["seller_key"]:
            s_row = conn.execute(
                "SELECT * FROM sellers WHERE seller_key = ?", (row["seller_key"],)
            ).fetchone()
            if s_row:
                h_rows = conn.execute(
                    """
                    SELECT username, display_name, source, observed_at
                    FROM seller_history
                    WHERE seller_key = ?
                    ORDER BY observed_at DESC, id DESC
                    """,
                    (row["seller_key"],),
                ).fetchall()
                seller_data = serialize_seller(s_row, [dict(h) for h in h_rows])

    payload = serialize_listing(row)
    payload["seller"] = seller_data
    return payload


@app.get("/api/sellers/{seller_key}")
def get_seller_detail(seller_key: str) -> Dict[str, Any]:
    with db_session() as conn:
        s_row = conn.execute(
            "SELECT * FROM sellers WHERE seller_key = ?", (seller_key,)
        ).fetchone()
        if not s_row:
            raise HTTPException(status_code=404, detail="Seller not found")
        h_rows = conn.execute(
            """
            SELECT username, display_name, source, observed_at
            FROM seller_history
            WHERE seller_key = ?
            ORDER BY observed_at DESC, id DESC
            """,
            (seller_key,),
        ).fetchall()
        l_rows = conn.execute(
            "SELECT * FROM listings WHERE seller_key = ? AND is_ad_relevant = 1 ORDER BY posted_at DESC LIMIT 30",
            (seller_key,),
        ).fetchall()

    seller = serialize_seller(s_row, [dict(h) for h in h_rows])
    seller["listings"] = [serialize_listing(r) for r in l_rows]
    return seller


@app.post("/api/sync")
async def trigger_sync(
    limit: Optional[int] = Query(default=None, ge=1, le=300),
    x_admin_token: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if settings.admin_token and x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token")
    return await sync_channel(limit=limit)


@app.post("/api/publish")
async def trigger_publish(
    force: bool = Query(default=True),
    x_admin_token: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if settings.admin_token and x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token")
    return await asyncio.to_thread(publish_snapshot_to_github, force)


@app.get("/api/media/{filename}")
def get_media(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    file_path = Path(settings.media_dir) / safe_name
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Media not found")
    return FileResponse(file_path)
