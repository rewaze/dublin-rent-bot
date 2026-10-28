"""Data model for a single rental listing."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Listing:
    id: str  # unique across sources; prefixed with the source, e.g. "daft:123"
    source: str  # which site this came from: "daft" / "myhome"
    title: str
    address: str
    url: str
    price_text: str
    price_value: Optional[int]  # monthly rent in EUR, if it could be parsed
    bedrooms: Optional[int]
    property_type: Optional[str]  # apartment / house / studio / room, etc.
    furnished: Optional[bool]
    image_url: Optional[str]
    publish_date: Optional[int]  # Daft publishDate, Unix epoch in milliseconds
