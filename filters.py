"""Decides whether a scraped listing matches a user's saved filters."""
from models import Listing


def matches(listing: Listing, saved_filters: dict) -> bool:
    if saved_filters.get("max_price"):
        # Unknown price + a price cap set -> can't confirm it's within budget,
        # so skip it (same stance as furnished below). This stops listings with
        # an unparseable price ("Price on request", odd formats) from slipping
        # through a max_price filter.
        if listing.price_value is None:
            return False
        if listing.price_value > saved_filters["max_price"]:
            return False

    if saved_filters.get("bedrooms"):
        if listing.bedrooms is None or listing.bedrooms < saved_filters["bedrooms"]:
            return False

    if saved_filters.get("room_type"):
        # room_type is a comma-separated list of chosen types (multi-select).
        # A listing matches if its property_type contains ANY chosen type.
        # NOTE: Daft search results don't expose property_type (it's always
        # None), so this filter currently never matches anything - it's a
        # forward-looking hook until we fetch per-listing detail pages.
        wanted = [t.strip().lower() for t in saved_filters["room_type"].split(",") if t.strip()]
        if wanted:
            prop = (listing.property_type or "").lower()
            if not prop or not any(t in prop for t in wanted):
                return False

    if saved_filters.get("furnished"):
        if listing.furnished is None:
            return False  # unknown -> can't confirm a match, so skip it
        wants_furnished = saved_filters["furnished"].lower() == "furnished"
        if listing.furnished != wants_furnished:
            return False

    return True
