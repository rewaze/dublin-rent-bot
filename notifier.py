"""Formats and sends Telegram notifications for new listings."""
import logging

from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import BadRequest

from models import Listing

logger = logging.getLogger(__name__)


def format_message(listing: Listing) -> str:
    price = listing.price_text or "Price on request"
    bedrooms = f"{listing.bedrooms} bed" if listing.bedrooms is not None else "Beds N/A"
    return (
        f"\U0001F3E0 <b>{listing.title}</b>\n"
        f"\U0001F4B6 {price}\n"
        f"\U0001F6CF {bedrooms}\n"
        f"\U0001F517 {listing.url}"
    )


async def send_listing(bot: Bot, chat_id: int, listing: Listing) -> None:
    text = format_message(listing)
    if listing.image_url:
        try:
            await bot.send_photo(
                chat_id=chat_id, photo=listing.image_url, caption=text, parse_mode=ParseMode.HTML
            )
            return
        except BadRequest:
            # Telegram fetches the photo itself and can fail to download it.
            # Fall back to text so the listing isn't retried forever.
            logger.warning("Photo rejected by Telegram, sending text only: %s", listing.image_url)
    await bot.send_message(chat_id=chat_id, text=text, parse_mode=ParseMode.HTML)
