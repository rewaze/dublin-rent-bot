"""
Scrapes MyHome.ie's Dublin rental search results.

Unlike Daft.ie, MyHome.ie serves the full structured listing data in the page
HTML (no browser needed): an Angular TransferState blob inside a
`<script type="application/json">` tag. The listings live under a key that
starts with "SEARCH_RESOLVER" -> "SearchResults" (a list of listing dicts).

A plain httpx GET with a realistic User-Agent returns HTTP 200 (verified
2026-10-28); MyHome does not sit behind the bot protection that blocks Daft,
Rent.ie, Let.ie and Property.ie.

We read only the first results page (~20 listings). That's enough for a poll
loop looking for *new* listings: the default order is roughly newest-first, so
fresh listings surface on page one, and per-chat dedup handles the rest.
"""
import json
import re
from typing import Optional

import httpx

from models import Listing

SEARCH_URL = "https://www.myhome.ie/rentals/dublin/property-to-rent"

# A real browser UA is required; the default httpx UA gets a 403.
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_JSON_BLOB_RE = re.compile(
    r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', re.S
)


def _parse_price(price_text: str) -> Optional[int]:
    """Extract a monthly EUR figure from strings like '€3,750 / month'."""
    if not price_text:
        return None
    match = re.search(r"€([\d,]+)", price_text)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _extract_search_results(html: str) -> list[dict]:
    """Pull the SearchResults list out of the TransferState JSON blob."""
    for blob in _JSON_BLOB_RE.findall(html):
        try:
            data = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        for key, value in data.items():
            if key.startswith("SEARCH_RESOLVER") and isinstance(value, dict):
                results = value.get("SearchResults")
                if isinstance(results, list):
                    return results
    raise RuntimeError(
        "Could not find SEARCH_RESOLVER.SearchResults in MyHome.ie page. The "
        "page structure may have changed; re-inspect the application/json blob."
    )


def _to_listing(raw: dict) -> Listing:
    """Convert a raw MyHome listing dict into our Listing model."""
    # Prefix the id with the source so Daft and MyHome numeric ids can't collide
    # in the per-chat seen_listings table (keyed by (chat_id, listing_id)).
    listing_id = f"myhome:{raw.get('PropertyId')}"
    title = raw.get("DisplayAddress") or raw.get("Address") or ""
    path = raw.get("BrochureUrl") or raw.get("SeoUrl") or ""
    url = f"https://www.myhome.ie{path}" if path else ""
    price_text = raw.get("PriceAsString") or ""

    beds = raw.get("NumberOfBeds")
    bedrooms = int(beds) if isinstance(beds, int) else None

    return Listing(
        id=listing_id,
        source="myhome",
        title=title,
        address=title,
        url=url,
        price_text=price_text,
        price_value=_parse_price(price_text),
        bedrooms=bedrooms,
        property_type=raw.get("PropertyType"),  # "House" / "Apartment" / "Studio"
        furnished=None,  # not exposed in MyHome search results
        image_url=raw.get("MainPhotoWeb") or raw.get("MainPhoto"),
        publish_date=None,  # MyHome gives ISO ActivatedOn, not used for filtering
    )


async def fetch_listings(search_url: Optional[str] = None) -> list[Listing]:
    url = search_url or SEARCH_URL
    async with httpx.AsyncClient(
        headers=_HEADERS, timeout=30.0, follow_redirects=True
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        html = resp.text
    raw_listings = _extract_search_results(html)
    return [_to_listing(r) for r in raw_listings]
