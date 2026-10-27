# Dublin Rent Bot

Telegram bot that watches Daft.ie for new Dublin rental listings and
notifies you when one matches your filters.

## Status

v1, single-user, Daft.ie only. The `venv/` used here already lives one
level up (`../venv`), with BeautifulSoup4 pre-installed.

**The Daft.ie scraper is verified.** Field mappings have been tested against
live Daft.ie output and confirmed to work.

**Daft.ie is behind Cloudflare bot protection.** Plain headless Playwright
gets served a "Just a moment..." challenge page instead of real content.
We use [Patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright-python)
(a stealth-patched Playwright fork) with a real, locally installed Chrome
in **headed mode** - a visible Chrome window will pop up each time the
scraper runs. Don't close it manually; let it finish. This is an arms race
Cloudflare could win again later with an update, in which case the scraper
would need re-patching.

## Setup

From the `dublin-rent-bot` folder, using the existing venv:

```
..\venv\Scripts\pip.exe install -r requirements.txt
..\venv\Scripts\patchright.exe install chrome
```

`.env` already has your bot token in it. `POLL_INTERVAL_MINUTES` defaults
to 10 - lower it if you want faster notifications (Dublin listings move
fast; nothing stops you going to 2-3 minutes).

### Run the bot

```
..\venv\Scripts\python.exe main.py
```

Then in Telegram, message your bot:

- `/start` - registers your chat and shows available commands
- `/filters` - shows your current filters
- `/maxprice 2000` - max monthly rent in EUR
- `/bedrooms 1` - minimum bedrooms
- `/roomtype apartment|house|studio|room`
- `/furnished furnished|unfurnished|any`

City defaults to Dublin; there's no `/city` command yet since only Dublin
was in scope for v1.

## How it works

- `scraper.py` - loads Daft's Dublin rental search with Patchright + real
  Chrome (to get past Cloudflare), reads the embedded listing data
- `filters.py` - checks a listing against a user's saved filters
- `storage.py` - SQLite: one row per chat's filters, plus a table of
  listing IDs already seen (dedup)
- `bot.py` - Telegram command handlers
- `notifier.py` - formats and sends the Telegram message for a match
- `main.py` - wires it together; polls every `POLL_INTERVAL_MINUTES`

## Known gaps / next steps

- `propertyType` (apartment/house/studio granularity) isn't available in
  Daft's search results - all listings come back as "Private Rental Sector".
  Would need to fetch individual listing pages to get this detail, which
  would be significantly slower.
- `furnished` status isn't reliably available from Daft's search results,
  so the `/furnished` filter may just never match anything. Would need to
  fetch each individual listing page.
- **Patchright's Cloudflare evasion is an arms race.** Patchright works by
  patching the specific ways Cloudflare detects headless Chromium (e.g.
  navigator.webdriver). If Cloudflare updates its detection in the future,
  the scraper will start seeing "Just a moment..." again and need a
  Patchright update. The persistent Chrome profile in `chrome_profile/`
  (gitignored) holds Cloudflare's clearance cookie across runs, making
  detection less frequent, but deletion/renewal may be needed if the
  pattern breaks.
- Single user only - `filters` is already keyed by `chat_id`, so adding
  more users later needs no schema change. `seen_listings` is currently
  global; if multi-user needs per-user "already notified" tracking, that's
  a separate table to add then.
- Only Daft.ie. Rent.ie would be the next site to add, as its own module
  alongside `scraper.py`.
- Runs on your machine for now; moving to a VPS later just means running
  `main.py` under systemd (or Docker) instead of a terminal window.
- You pasted the bot token in chat - consider revoking and regenerating it
  via @BotFather (`/revoke`) once things are working, just to be safe.
