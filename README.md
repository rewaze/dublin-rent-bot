# Dublin Rent Bot

A Telegram bot that watches Dublin rental listings on **Daft.ie** and **MyHome.ie** and sends you a message as soon as a new listing matches your filters. Dublin's rental market moves fast: good places are gone within hours, so being notified in minutes instead of refreshing websites makes a real difference.

Built for my own flat search after moving to Ireland in 2026.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![python-telegram-bot](https://img.shields.io/badge/python--telegram--bot-21-26A5E4) ![SQLite](https://img.shields.io/badge/DB-SQLite-lightgrey)

## Features

- **Two listing sources** polled every few minutes (configurable). If one source fails, the others are still checked.
- **Setup wizard** in Telegram with button keyboards: max price, bedrooms (multi-select), property type, furnished / unfurnished.
- **Instant notifications** with photo, price, address, bedrooms and a link to the listing.
- **Multi-user**: every chat has its own filters and its own "already seen" history, so users never get the same listing twice and don't affect each other.
- **Seen list**: buttons linking to the listings you were sent in the last 7 days.
- **Pause / resume** the search without losing your filters.
- Users who block the bot are removed automatically, so one dead chat doesn't break the polling loop.

## How it works

```
 ┌──────────── every N minutes (job queue) ────────────┐
 │                                                     │
 │  daft_scraper.py ──┐                                │
 │                    ├──► Listing objects ──► filters.py ──► new for this chat? ──► notifier.py ──► Telegram
 │  myhome_scraper.py ┘                         (per chat)     (storage.py, SQLite)
 └─────────────────────────────────────────────────────┘
```

| File | Role |
|---|---|
| `main.py` | entry point: registers handlers, schedules the polling job, loops over sources and chats |
| `bot.py` | Telegram UI: welcome screen, setup wizard, main menu, filters submenu, seen list |
| `daft_scraper.py` | Daft.ie: loads the search page in Chrome (via Patchright) and reads the listing JSON embedded in the page (`__NEXT_DATA__`) |
| `myhome_scraper.py` | MyHome.ie: plain `httpx` request, parses the JSON state embedded in the HTML |
| `filters.py` | decides whether a listing matches a user's filters |
| `storage.py` | SQLite: per-chat filters and per-chat seen listings, with a small schema migration |
| `notifier.py` | formats and sends the listing message |
| `models.py` | `Listing` dataclass shared by all sources |
| `debug_daft_structure.py` | helper that dumps Daft.ie's page data, used when the site's structure changes |

**Design notes**

- Both sites are read from the structured JSON they already embed for their own front-end, not by parsing HTML layout. This is more stable when the design changes.
- Listing IDs are prefixed with the source (`daft:123`, `myhome:456`), so the two sources can't collide.
- Filters are strict on price and bedrooms: if a listing has an unknown price and you set a max price, it's skipped. Property type and furnished status are often missing from search results, so for those an unknown value is let through rather than hiding every listing.
- Daft.ie doesn't serve its page to headless browsers, so the scraper uses a real Chrome window (moved off-screen) through Patchright, a Playwright fork. MyHome.ie works with a simple HTTP request.

## Setup

Requires Python 3.10+, Google Chrome, and a bot token from [@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/rewaze/dublin-rent-bot.git
cd dublin-rent-bot
python -m venv venv
venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
patchright install chrome

copy .env.example .env         # Linux/macOS: cp .env.example .env
# then put your bot token into .env
python main.py
```

Open your bot in Telegram, press **Start** and go through the setup wizard.

**Configuration** (`.env`):

| Variable | Default | Meaning |
|---|---|---|
| `BOT_TOKEN` | (required) | Telegram bot token |
| `POLL_INTERVAL_MINUTES` | `10` | how often the sites are checked |
| `DAFT_SEARCH_URL` | Dublin City, newest first | Daft.ie search to watch |
| `DB_PATH` | `data/bot.db` | SQLite database location |

## Status and roadmap

Currently runs on my own machine. Next steps:

- [ ] Deploy to a Linux VPS as a `systemd` service (Daft.ie needs a headed Chrome, so it will run under a virtual display, Xvfb)
- [ ] Favourites: save listings from a notification (the menu button is already there)
- [ ] More areas than Dublin City, selectable in the wizard
- [ ] Read the listing detail page to fill in property type and furnished status

## Responsible use

This is a personal tool. It requests one search page per site per polling interval (every 10 minutes by default), which is roughly the traffic of one person refreshing the page. It only reads public listing data and doesn't store anything except what is sent to the user. Check each site's terms before using it.
