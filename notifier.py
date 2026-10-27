"""Formats and sends Telegram notifications for new listings."""
from telegram import Bot
from telegram.constants import ParseMode

from models import Listing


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
        await bot.send_photo(
            chat_id=chat_id, photo=listing.image_url, caption=text, parse_mode=ParseMode.HTML
        )
    else:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode=ParseMode.HTML)
