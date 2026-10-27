"""Configuration loaded from environment variables (.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

POLL_INTERVAL_MINUTES = int(os.getenv("POLL_INTERVAL_MINUTES", "10"))

DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "data" / "bot.db"))

# sort=publishDateDesc = "Latest" order, so newest listings come first instead
# of Daft's default order, which pushes paid FEATURED listings to the top.
DAFT_SEARCH_URL = os.getenv(
    "DAFT_SEARCH_URL",
    "https://www.daft.ie/property-for-rent/dublin-city?sort=publishDateDesc",
)
