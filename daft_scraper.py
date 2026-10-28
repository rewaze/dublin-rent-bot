"""
Scrapes Daft.ie's rental search results for Dublin using Patchright.

Daft.ie has no public API and sits behind Cloudflare bot protection, which
blocks plain headless Playwright. We use Patchright (a stealth-patched
Playwright fork) with a real, locally installed Chrome in headed mode, and
read the listing data embedded in the page as JSON (Next.js's
"__NEXT_DATA__" blob). The field mappings below have been verified against
live Daft.ie output as of 2026-10-01.
"""
import json
import re
from pathlib import Path
from typing import Optional

from patchright.async_api import async_playwright

import config
from models import Listing

USER_DATA_DIR = Path(__file__).parent / "chrome_profile"


async def fetch_raw_next_data(url: str) -> dict:
    """Load a Daft.ie page and return its embedded __NEXT_DATA__ JSON."""
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            channel="chrome",
            # Headed is required: Cloudflare blocks headless Chrome even with
            # Patchright (verified - headless gets the challenge page). We can't
            # hide the window outright, so we shove it far off-screen past all
            # monitors and start it minimized, so it doesn't interrupt you.
            headless=False,
            no_viewport=True,
            args=[
                "--window-position=-32000,-32000",
                "--start-minimized",
            ],
        )
        try:
            page = await context.new_page()
            # "networkidle" is unreliable on sites with continuous background
            # traffic (ads, analytics) - Daft.ie never fully goes quiet, so we
            # wait for the DOM instead, then specifically for the data we need.
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            try:
                await page.wait_for_selector("script#__NEXT_DATA__", timeout=15000)
            except Exception:
                pass  # handled by the None-check below
            script = await page.query_selector("script#__NEXT_DATA__")
            if script is None:
                raise RuntimeError(
                    "Could not find __NEXT_DATA__ on the page. Daft.ie's page "
                    "structure may differ from what this scraper expects. Run "
                    "debug_daft_structure.py to inspect the current structure."
                )
            raw = await script.inner_text()
            return json.loads(raw)
        finally:
            await context.close()


def _parse_price(price_text: str) -> Optional[int]:
    """Extract a monthly EUR figure from strings like 'From €2,200 per month' or '€2,450+'."""
    if not price_text:
        return None
    match = re.search(r"€([\d,]+)", price_text)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _parse_bedrooms(num_beds_str: str) -> Optional[int]:
    """Extract minimum bedroom count from strings like '1 bed', '1 & 2 bed', '1, 2 & 3 bed'."""
    if not num_beds_str:
        return None
    match = re.search(r"(\d+)", num_beds_str)
    return int(match.group(1)) if match else None


def _extract_listings(next_data: dict) -> list[dict]:
    """Pull the raw listing dicts out of the __NEXT_DATA__ payload. Best guess - see module docstring."""
    try:
        return next_data["props"]["pageProps"]["listings"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError(
            "Unexpected __NEXT_DATA__ structure: couldn't find "
            "props.pageProps.listings. Run debug_daft_structure.py and check "
            "daft_debug_output.json to find the real path, then fix "
            "_extract_listings() in daft_scraper.py."
        ) from exc


def _to_listing(raw: dict) -> Listing:
    """Convert a raw Daft listing dict into our Listing model."""
    listing = raw.get("listing", raw)
    # Prefix the id with the source so Daft and MyHome numeric ids can't collide
    # in the per-chat seen_listings table (keyed by (chat_id, listing_id)).
    listing_id = f"daft:{listing.get('id')}"
    seo_path = listing.get("seoFriendlyPath", "")
    url = f"https://www.daft.ie{seo_path}" if seo_path else ""
    price_text = listing.get("price", "")

    # Extract first image URL
    images = listing.get("media", {}).get("images", [])
    image_url = images[0].get("size720x480") if images else None

    return Listing(
        id=listing_id,
        source="daft",
        title=listing.get("title", ""),
        address=listing.get("title", ""),
        url=url,
        price_text=price_text,
        price_value=_parse_price(price_text),
        bedrooms=_parse_bedrooms(listing.get("numBedrooms", "")),
        property_type=None,  # Daft search results don't distinguish apartment/house/studio
        furnished=None,  # not reliably present on search results
        image_url=image_url,
        publish_date=listing.get("publishDate"),
    )


async def fetch_listings(search_url: Optional[str] = None) -> list[Listing]:
    url = search_url or config.DAFT_SEARCH_URL
    next_data = await fetch_raw_next_data(url)
    raw_listings = _extract_listings(next_data)
    return [_to_listing(r) for r in raw_listings]
