"""SQLite storage for per-chat filters and per-chat seen-listing dedup.

Both tables are keyed by chat_id. seen_listings tracks "already notified" PER
USER: the same listing can be new to one chat and already-seen by another, so a
user with wide filters no longer "eats" listings before others are notified.
Listing details (title/price/url/bedrooms) are stored per row so each user's
"viewed" list is readable and independent.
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
        # Migration to per-user seen tracking. The old seen_listings was keyed
        # by listing_id alone (global). We rebuild it keyed by (chat_id,
        # listing_id). Per the chosen migration, old global rows are dropped -
        # everyone starts fresh and gets the current feed once.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(seen_listings)")}
        if "chat_id" not in cols:
            conn.execute("DROP TABLE IF EXISTS seen_listings")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_listings (
                chat_id INTEGER NOT NULL,
                listing_id TEXT NOT NULL,
                title TEXT,
                price TEXT,
                url TEXT,
                bedrooms INTEGER,
                first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (chat_id, listing_id)
            )
            """
        )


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


def remove_chat(chat_id: int) -> None:
    """Drop a chat's filters and seen history (e.g. it blocked the bot)."""
    with _connect() as conn:
        conn.execute("DELETE FROM filters WHERE chat_id = ?", (chat_id,))
        conn.execute("DELETE FROM seen_listings WHERE chat_id = ?", (chat_id,))


def set_filter(chat_id: int, field: str, value) -> None:
    if field not in _VALID_FILTER_FIELDS:
        raise ValueError(f"Unknown filter field: {field}")
    with _connect() as conn:
        conn.execute(f"UPDATE filters SET {field} = ? WHERE chat_id = ?", (value, chat_id))


def is_seen(chat_id: int, listing_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_listings WHERE chat_id = ? AND listing_id = ?",
            (chat_id, listing_id),
        ).fetchone()
        return row is not None


def mark_seen(
    chat_id: int,
    listing_id: str,
    title: str = None,
    price: str = None,
    url: str = None,
    bedrooms: int = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO seen_listings "
            "(chat_id, listing_id, title, price, url, bedrooms) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, listing_id, title, price, url, bedrooms),
        )


def get_recent_seen(chat_id: int, days: int = 7) -> list[dict]:
    """Listings this chat was notified about within the last `days`, newest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT listing_id, title, price, url, bedrooms, first_seen_at FROM seen_listings "
            "WHERE chat_id = ? AND first_seen_at >= datetime('now', ?) "
            "ORDER BY first_seen_at DESC",
            (chat_id, f"-{days} days"),
        ).fetchall()
        return [dict(r) for r in rows]
