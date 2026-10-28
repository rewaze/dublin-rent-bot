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
        # bedrooms is a comma-separated set of chosen counts (multi-select),
        # e.g. "1,2". A listing matches only if its exact bedroom count is in
        # the set. Unknown count + a bedrooms filter set -> can't confirm, skip
        # it (same stance as max_price above).
        wanted = {
            int(n) for n in str(saved_filters["bedrooms"]).split(",") if n.strip().isdigit()
        }
        if wanted:
            if listing.bedrooms is None or listing.bedrooms not in wanted:
                return False

    if saved_filters.get("room_type"):
        # room_type is a comma-separated list of chosen types (multi-select).
        # A listing matches if its property_type contains ANY chosen type.
        # Daft search results don't expose property_type (it's always None), so
        # when it's unknown we DON'T reject - we let the listing through rather
        # than silently dropping every listing for anyone who set this filter.
        wanted = [t.strip().lower() for t in saved_filters["room_type"].split(",") if t.strip()]
        if wanted and listing.property_type is not None:
            prop = listing.property_type.lower()
            if not any(t in prop for t in wanted):
                return False

    if saved_filters.get("furnished"):
        # Same stance as room_type: Daft search results don't expose furnished
        # (always None), so an unknown value passes rather than dropping every
        # listing for anyone who set this filter.
        if listing.furnished is not None:
            wants_furnished = saved_filters["furnished"].lower() == "furnished"
            if listing.furnished != wants_furnished:
                return False

    return True
