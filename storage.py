"""SQLite storage for per-chat filters and seen-listing dedup.

filters is already keyed by chat_id, so adding multi-user support later is
just "more rows" - no schema change needed for that part.

seen_listings is a single global table (a listing is either new or not,
regardless of who's looking). If multi-user needs per-user "already
notified" tracking later (e.g. a second user adds filters that would have
matched an older listing), that's a separate table to add then - not
something to guess at now.
"""
import sqlite3
from pathlib import Path

import config

DEFAULT_FILTERS = {
    "city": "dublin-city",
    "max_price": None,
    "bedrooms": None,
    "room_type": None,  # e.g. "apartment", "house", "studio", "room"
    "furnished": None,  # "furnished" / "unfurnished" / None (any)
}

_VALID_FILTER_FIELDS = {"city", "max_price", "bedrooms", "room_type", "furnished"}


def _connect() -> sqlite3.Connection:
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS filters (
                chat_id INTEGER PRIMARY KEY,
                city TEXT NOT NULL DEFAULT 'dublin-city',
                max_price INTEGER,
                bedrooms INTEGER,
                room_type TEXT,
                furnished TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_listings (
                listing_id TEXT PRIMARY KEY,
                first_seen_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        # Migration: older DBs have seen_listings with only listing_id. Add the
        # detail columns so the "viewed" list can show readable entries.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(seen_listings)")}
        for col in ("title", "price", "url"):
            if col not in cols:
                conn.execute(f"ALTER TABLE seen_listings ADD COLUMN {col} TEXT")
        if "bedrooms" not in cols:
            conn.execute("ALTER TABLE seen_listings ADD COLUMN bedrooms INTEGER")


def register_chat(chat_id: int) -> None:
    """Ensure a filters row exists for this chat (called on /start)."""
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO filters (chat_id, city) VALUES (?, ?)",
            (chat_id, DEFAULT_FILTERS["city"]),
        )


def get_filters(chat_id: int) -> dict:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM filters WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if row is None:
            return {"chat_id": chat_id, **DEFAULT_FILTERS}
        return dict(row)


def get_all_chat_ids() -> list[int]:
    with _connect() as conn:
        rows = conn.execute("SELECT chat_id FROM filters").fetchall()
        return [r["chat_id"] for r in rows]


def set_filter(chat_id: int, field: str, value) -> None:
    if field not in _VALID_FILTER_FIELDS:
        raise ValueError(f"Unknown filter field: {field}")
    with _connect() as conn:
        conn.execute(f"UPDATE filters SET {field} = ? WHERE chat_id = ?", (value, chat_id))


def is_seen(listing_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_listings WHERE listing_id = ?", (listing_id,)
        ).fetchone()
        return row is not None


def mark_seen(
    listing_id: str,
    title: str = None,
    price: str = None,
    url: str = None,
    bedrooms: int = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO seen_listings (listing_id, title, price, url, bedrooms) "
            "VALUES (?, ?, ?, ?, ?)",
            (listing_id, title, price, url, bedrooms),
        )


def get_recent_seen(days: int = 7) -> list[dict]:
    """Listings first seen within the last `days`, newest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT listing_id, title, price, url, bedrooms, first_seen_at FROM seen_listings "
            "WHERE first_seen_at >= datetime('now', ?) "
            "ORDER BY first_seen_at DESC",
            (f"-{days} days",),
        ).fetchall()
        return [dict(r) for r in rows]
