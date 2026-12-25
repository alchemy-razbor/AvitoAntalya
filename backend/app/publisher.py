import json
import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from PIL import Image

from .ai import resolve_ai_provider
from .categories import ANTALYA_AREAS, CATEGORIES, CURRENCIES
from .config import settings
from .database import db_session, serialize_listing, serialize_seller, utc_now_iso
from .parser import resolve_parser_mode

logger = logging.getLogger(__name__)

_last_publish_ts: float = 0.0


def _compress_photo(src: Path, dst: Path, max_size: int = 800, quality: int = 76) -> bool:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as img:
            if img.mode in ("RGBA", "P", "LA"):
                img = img.convert("RGB")
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            img.save(dst, format="JPEG", quality=quality, optimize=True)
        return True
    except Exception as exc:
        logger.warning("Failed to compress %s: %s", src.name, exc)
        try:
            shutil.copy2(src, dst)
            return True
        except Exception:
            return False


def build_snapshot_files(out_dir: Path, limit: Optional[int] = None) -> Dict[str, Any]:
    """
    Exports current SQLite state into static JSON files + compressed JPEG previews
    ready to be served by GitHub Pages over HTTPS.
    """
    export_limit = limit or settings.github_export_limit
    media_out = out_dir / "media"
    media_out.mkdir(parents=True, exist_ok=True)

    valid_where = (
        "is_ad_relevant = 1 "
        "AND photos IS NOT NULL AND photos != '[]' "
        "AND TRIM(COALESCE(description, '')) != '' "
        "AND LOWER(TRIM(COALESCE(description, ''))) != 'фото без описания' "
        "AND LOWER(TRIM(COALESCE(title, ''))) != 'фото без описания'"
    )

    with db_session() as conn:
        cat_rows = conn.execute(
            f"""
            SELECT category, COUNT(*) AS cnt
            FROM listings
            WHERE {valid_where}
            GROUP BY category
            """
        ).fetchall()
        cat_counts = {r["category"]: r["cnt"] for r in cat_rows}

        total_listings = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM listings WHERE {valid_where}"
        ).fetchone()["cnt"]
        high_risk = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM listings WHERE {valid_where} AND risk_level = 'high'"
        ).fetchone()["cnt"]
        medium_risk = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM listings WHERE {valid_where} AND risk_level = 'medium'"
        ).fetchone()["cnt"]
        sellers_total = conn.execute("SELECT COUNT(*) AS cnt FROM sellers").fetchone()["cnt"]
        sellers_changed = conn.execute(
            "SELECT COUNT(*) AS cnt FROM sellers WHERE username_changes_180d > 0"
        ).fetchone()["cnt"]
        sync_row = conn.execute(
            "SELECT * FROM sync_state WHERE channel = ?", (settings.telegram_channel,)
        ).fetchone()

        rows = conn.execute(
            f"""
            SELECT *
            FROM listings
            WHERE {valid_where}
            ORDER BY posted_at DESC
            LIMIT ?
            """,
            (export_limit,),
        ).fetchall()

        seller_keys = list({r["seller_key"] for r in rows if r["seller_key"]})
        sellers_map: Dict[str, Any] = {}
        if seller_keys:
            placeholders = ",".join("?" for _ in seller_keys)
            s_rows = conn.execute(
                f"SELECT * FROM sellers WHERE seller_key IN ({placeholders})",
                seller_keys,
            ).fetchall()
            h_rows = conn.execute(
                f"""
                SELECT seller_key, username, display_name, source, observed_at
                FROM seller_history
                WHERE seller_key IN ({placeholders})
                ORDER BY observed_at DESC, id DESC
                """,
                seller_keys,
            ).fetchall()
            hist_by_key: Dict[str, List[Dict[str, Any]]] = {}
            for h in h_rows:
                hist_by_key.setdefault(h["seller_key"], []).append(
                    {
                        "username": h["username"],
                        "display_name": h["display_name"],
                        "source": h["source"],
                        "observed_at": h["observed_at"],
                    }
                )
            for sr in s_rows:
                sellers_map[sr["seller_key"]] = serialize_seller(
                    sr, hist_by_key.get(sr["seller_key"], [])
                )

    exported_items: List[Dict[str, Any]] = []
    exported_photos = 0
    for r in rows:
        item = serialize_listing(r)
        if item.get("seller_key") in sellers_map:
            item["seller"] = sellers_map[item["seller_key"]]
        # Rewrite local /api/media/<name> -> compressed ./data/media/<stem>.jpg
        new_photos: List[str] = []
        for p in item.get("photos", [])[:4]:
            if isinstance(p, str) and p.startswith("/api/media/"):
                filename = Path(p).name
                src = Path(settings.media_dir) / filename
                if src.exists():
                    out_name = f"{src.stem}.jpg"
                    dst = media_out / out_name
                    if _compress_photo(src, dst):
                        new_photos.append(f"./data/media/{out_name}")
                        exported_photos += 1
            elif isinstance(p, str) and (p.startswith("http://") or p.startswith("https://")):
                new_photos.append(p)
        if not new_photos:
            continue
        item["photos"] = new_photos
        exported_items.append(item)

    now_iso = utc_now_iso()
    categories_payload = {
        "categories": [{**c, "count": cat_counts.get(c["id"], 0)} for c in CATEGORIES],
        "areas": ANTALYA_AREAS,
        "currencies": CURRENCIES,
        "exported_at": now_iso,
    }
    stats_payload = {
        "channel": settings.telegram_channel,
        "total_listings": total_listings,
        "exported_listings": len(exported_items),
        "high_risk_listings": high_risk,
        "medium_risk_listings": medium_risk,
        "sellers_total": sellers_total,
        "sellers_with_username_changes": sellers_changed,
        "ai_provider": resolve_ai_provider(),
        "ai_model": settings.ai_model,
        "parser_mode": resolve_parser_mode(),
        "exported_at": now_iso,
        "sync": dict(sync_row) if sync_row else None,
    }
    listings_payload = {
        "items": exported_items,
        "total": len(exported_items),
        "exported_at": now_iso,
    }

    (out_dir / "categories.json").write_text(
        json.dumps(categories_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (out_dir / "stats.json").write_text(
        json.dumps(stats_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (out_dir / "listings.json").write_text(
        json.dumps(listings_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    return {
        "listings": len(exported_items),
        "photos": exported_photos,
        "exported_at": now_iso,
    }


def publish_snapshot_to_github(force: bool = False) -> Dict[str, Any]:
    """
    Exports static JSON + compressed photos and force-pushes a single orphan commit
    to the dedicated `github_data_branch` (default: `data`), keeping repo size small.
    """
    global _last_publish_ts

    if not settings.github_token or not settings.github_repo:
        return {"status": "skipped", "reason": "GITHUB_TOKEN or GITHUB_REPO not configured"}

    now = time.monotonic()
    if not force and _last_publish_ts > 0:
        elapsed = now - _last_publish_ts
        if elapsed < settings.github_min_publish_interval_seconds:
            return {
                "status": "throttled",
                "retry_in_seconds": round(settings.github_min_publish_interval_seconds - elapsed),
            }

    branch = settings.github_data_branch.strip() or "data"
    repo_url = f"https://x-access-token:{settings.github_token}@github.com/{settings.github_repo}.git"

    with tempfile.TemporaryDirectory(prefix="baraholka_pub_") as tmpdir:
        tmp_path = Path(tmpdir)
        meta = build_snapshot_files(tmp_path)

        env = {"GIT_TERMINAL_PROMPT": "0"}
        try:
            subprocess.run(["git", "init", "-b", branch], cwd=tmp_path, check=True, env=env, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Antalya Baraholka Bot"], cwd=tmp_path, check=True, env=env, capture_output=True)
            subprocess.run(["git", "config", "user.email", "bot@antalya-baraholka.local"], cwd=tmp_path, check=True, env=env, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, env=env, capture_output=True)
            msg = f"data: {meta['listings']} listings ({meta['exported_at']})"
            subprocess.run(["git", "commit", "-m", msg], cwd=tmp_path, check=True, env=env, capture_output=True)
            subprocess.run(["git", "remote", "add", "origin", repo_url], cwd=tmp_path, check=True, env=env, capture_output=True)
            subprocess.run(["git", "push", "--force", "origin", branch], cwd=tmp_path, check=True, env=env, capture_output=True)
        except subprocess.CalledProcessError as exc:
            # Never log repo_url containing token!
            stderr = (exc.stderr or b"").decode("utf-8", errors="replace").replace(settings.github_token, "***")
            logger.error("GitHub publish failed: %s", stderr[:500])
            return {"status": "error", "error": stderr[:300]}

    _last_publish_ts = now
    dispatch_status = _trigger_pages_workflow()
    logger.info(
        "Published snapshot to %s@%s: %d listings, %d photos (workflow_dispatch=%s)",
        settings.github_repo,
        branch,
        meta["listings"],
        meta["photos"],
        dispatch_status,
    )
    return {
        "status": "ok",
        "repo": settings.github_repo,
        "branch": branch,
        "workflow_dispatch": dispatch_status,
        **meta,
    }


def _trigger_pages_workflow() -> str:
    """
    Triggers GitHub Actions `deploy-pages.yml` on branch `main` so GitHub Pages
    rebuilds with the freshly pushed `data` branch.
    Requires `Actions: Read and write` permission on GITHUB_TOKEN.
    """
    if not settings.github_token or not settings.github_repo:
        return "skipped"
    url = f"https://api.github.com/repos/{settings.github_repo}/actions/workflows/deploy-pages.yml/dispatches"
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.post(url, headers=headers, json={"ref": "main"})
        if resp.status_code in (200, 201, 204):
            return "triggered"
        logger.warning("GitHub workflow_dispatch returned HTTP %s: %s", resp.status_code, resp.text[:200])
        return f"http_{resp.status_code}"
    except Exception as exc:
        logger.warning("GitHub workflow_dispatch failed: %s", exc)
        return "error"
