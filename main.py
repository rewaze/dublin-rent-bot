"""Entry point: starts the Telegram bot and the periodic Daft.ie poll job."""
import logging

from telegram.error import Forbidden
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters as tg_filters,
)

import bot
import config
import filters as filters_module
import notifier
import scraper
import storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),  # console, as before
        logging.FileHandler("bot.log", encoding="utf-8"),  # persisted for later review
    ],
)
logger = logging.getLogger(__name__)


async def poll_daft(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_ids = storage.get_all_chat_ids()
    if not chat_ids:
        return  # nobody has run /start yet

    try:
        listings = await scraper.fetch_listings()
    except Exception:
        logger.exception("Failed to fetch Daft.ie listings")
        return

    # Per-user dedup: each chat tracks its own "seen" set, so a user with wide
    # filters no longer consumes listings before other users are notified.
    sent_count = 0
    for chat_id in chat_ids:
        user_filters = storage.get_filters(chat_id)
        if user_filters.get("paused"):
            continue  # this chat paused the search
        for listing in listings:
            if storage.is_seen(chat_id, listing.id):
                continue
            if not filters_module.matches(listing, user_filters):
                continue
            # Matches and is new for this chat: notify, then mark seen so the
            # viewed list reflects exactly what this user was sent.
            try:
                await notifier.send_listing(context.bot, chat_id, listing)
            except Forbidden:
                # The user blocked the bot (or deleted the chat). Drop them so
                # they stop breaking the poll; they can /start again later.
                logger.info("Chat %s blocked the bot; removing it", chat_id)
                storage.remove_chat(chat_id)
                break  # stop sending to this dead chat
            storage.mark_seen(
                chat_id,
                listing.id,
                title=listing.title,
                price=listing.price_text,
                url=listing.url,
                bedrooms=listing.bedrooms,
            )
            sent_count += 1

    logger.info(
        "%d listings, %d sent across %d chat(s)",
        len(listings),
        sent_count,
        len(chat_ids),
    )


def main() -> None:
    storage.init_db()

    application = Application.builder().token(config.BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("menu", bot.menu))
    application.add_handler(
        MessageHandler(tg_filters.TEXT & ~tg_filters.COMMAND, bot.handle_text)
    )
    application.add_handler(CallbackQueryHandler(bot.handle_callback))

    application.job_queue.run_repeating(
        poll_daft, interval=config.POLL_INTERVAL_MINUTES * 60, first=10
    )

    logger.info("Starting bot, polling every %d minutes", config.POLL_INTERVAL_MINUTES)
    application.run_polling()


if __name__ == "__main__":
    import asyncio
    asyncio.set_event_loop(asyncio.new_event_loop())
    main()
