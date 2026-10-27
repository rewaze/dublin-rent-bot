"""Telegram handlers: persistent reply keyboard + inline pickers.

Menu structure:
  /start -> bottom keyboard: [My filters] [My saved] [Viewed list]
    My filters  -> inline pickers for max price / bedrooms / room type / furnished
    My saved    -> placeholder (under construction)
    Viewed list -> listings shown in the last 7 days, brief

Room type is a MULTI-select toggle (apartment + house + ...), stored in the DB
as a comma-separated string. Callback data is "field:value".
"""
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes

import storage

ROOM_TYPES = ["apartment", "house", "studio", "room"]

MAXPRICE_PRESETS = [1500, 2000, 2500, 3000, 3500]
BEDROOM_PRESETS = [1, 2, 3, 4]

# Persistent bottom-keyboard button labels.
BTN_FILTERS = "⚙️ My filters"
BTN_SAVED = "⭐ My saved"
BTN_VIEWED = "👁 Viewed list"


def _main_keyboard() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(BTN_FILTERS)],
        [KeyboardButton(BTN_SAVED), KeyboardButton(BTN_VIEWED)],
    ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def _filters_inline() -> InlineKeyboardMarkup:
    """The 'My filters' sub-menu: one button per filter."""
    rows = [
        [InlineKeyboardButton("💶 Max price", callback_data="menu:maxprice")],
        [InlineKeyboardButton("🛏 Min bedrooms", callback_data="menu:bedrooms")],
        [InlineKeyboardButton("🏠 Room type", callback_data="menu:roomtype")],
        [InlineKeyboardButton("🛋 Furnished", callback_data="menu:furnished")],
    ]
    return InlineKeyboardMarkup(rows)


def _maxprice_inline() -> InlineKeyboardMarkup:
    buttons = [InlineKeyboardButton(f"€{p}", callback_data=f"maxprice:{p}") for p in MAXPRICE_PRESETS]
    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    rows.append([InlineKeyboardButton("Any", callback_data="maxprice:any")])
    rows.append([InlineKeyboardButton("« Back", callback_data="menu:filters")])
    return InlineKeyboardMarkup(rows)


def _bedrooms_inline() -> InlineKeyboardMarkup:
    buttons = [InlineKeyboardButton(str(n), callback_data=f"bedrooms:{n}") for n in BEDROOM_PRESETS]
    rows = [buttons, [InlineKeyboardButton("Any", callback_data="bedrooms:any")]]
    rows.append([InlineKeyboardButton("« Back", callback_data="menu:filters")])
    return InlineKeyboardMarkup(rows)


def _roomtype_inline(chat_id: int) -> InlineKeyboardMarkup:
    """Toggle keyboard: each type shows ✅/☐ for its current on/off state."""
    selected = _selected_room_types(chat_id)
    rows = []
    for t in ROOM_TYPES:
        mark = "✅" if t in selected else "☐"
        rows.append([InlineKeyboardButton(f"{mark} {t.capitalize()}", callback_data=f"roomtype:{t}")])
    rows.append([InlineKeyboardButton("« Back", callback_data="menu:filters")])
    return InlineKeyboardMarkup(rows)


def _furnished_inline() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("Furnished", callback_data="furnished:furnished"),
            InlineKeyboardButton("Unfurnished", callback_data="furnished:unfurnished"),
        ],
        [InlineKeyboardButton("Any", callback_data="furnished:any")],
        [InlineKeyboardButton("« Back", callback_data="menu:filters")],
    ]
    return InlineKeyboardMarkup(rows)


def _selected_room_types(chat_id: int) -> set:
    raw = storage.get_filters(chat_id).get("room_type") or ""
    return {t.strip() for t in raw.split(",") if t.strip()}


def _filters_text(chat_id: int) -> str:
    f = storage.get_filters(chat_id)
    lines = [
        f"City: {f['city']}",
        f"Max price: {f['max_price'] or 'any'}",
        f"Min bedrooms: {f['bedrooms'] or 'any'}",
        f"Room type: {f['room_type'] or 'any'}",
        f"Furnished: {f['furnished'] or 'any'}",
    ]
    return "Your filters:\n" + "\n".join(lines)


VIEWED_LIMIT = 15  # how many listing buttons to show
_BUTTON_MAXLEN = 40  # Telegram truncates longer anyway; keep it tidy


def _area_from_title(title: str) -> str:
    """Best-effort area from the Daft title's comma-separated parts.

    The last chunk is often just the county ('Co. Dublin'); when so, prefer the
    more specific part before it (e.g. 'Tallaght, Co. Dublin' -> 'Tallaght').
    """
    parts = [p.strip() for p in (title or "").split(",") if p.strip()]
    if not parts:
        return ""
    last = parts[-1]
    if last.lower() in {"co. dublin", "dublin"} and len(parts) >= 2:
        return parts[-2]
    return last


def _short_price(price: str) -> str:
    """'From €2,400 per month' / '€2,300 per month' -> '€2400'."""
    if not price:
        return "€?"
    digits = "".join(ch for ch in price if ch.isdigit())
    return f"€{digits}" if digits else "€?"


def _button_label(idx: int, row: dict) -> str:
    beds = row.get("bedrooms")
    beds_str = f"{beds}bd" if beds else "?bd"
    label = f"{idx} · {_short_price(row.get('price'))} · {beds_str} · {_area_from_title(row.get('title'))}"
    return label[:_BUTTON_MAXLEN]


def _viewed_keyboard(chat_id: int, days: int = 7):
    """Inline keyboard of this chat's recent listings; each button links out.

    Returns (text, InlineKeyboardMarkup|None). Only rows with a URL become
    buttons (older rows predate detail-saving and have no link).
    """
    rows = [r for r in storage.get_recent_seen(chat_id, days=days) if r.get("url")]
    if not rows:
        return (f"No listings shown in the last {days} days yet.", None)
    rows = rows[:VIEWED_LIMIT]
    buttons = [
        [InlineKeyboardButton(_button_label(i, r), url=r["url"])]
        for i, r in enumerate(rows, start=1)
    ]
    text = f"Shown in the last {days} days (tap to open on Daft):"
    return (text, InlineKeyboardMarkup(buttons))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    storage.register_chat(update.effective_chat.id)
    await update.message.reply_text(
        "Dublin rent bot is watching Daft.ie for you.\n"
        "Use the menu below.",
        reply_markup=_main_keyboard(),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catch taps on the persistent bottom keyboard (they arrive as text)."""
    chat_id = update.effective_chat.id
    storage.register_chat(chat_id)
    text = update.message.text

    if text == BTN_FILTERS:
        await update.message.reply_text(_filters_text(chat_id), reply_markup=_filters_inline())
    elif text == BTN_SAVED:
        await update.message.reply_text(
            "⭐ My saved\n\nUnder construction — saving listings is coming later."
        )
    elif text == BTN_VIEWED:
        msg, keyboard = _viewed_keyboard(chat_id)
        await update.message.reply_text(msg, reply_markup=keyboard)
    # anything else: ignore free text


# "menu:<name>" -> builder for the inline keyboard to show.
_MENUS = {
    "filters": lambda chat_id: _filters_inline(),
    "maxprice": lambda chat_id: _maxprice_inline(),
    "bedrooms": lambda chat_id: _bedrooms_inline(),
    "roomtype": lambda chat_id: _roomtype_inline(chat_id),
    "furnished": lambda chat_id: _furnished_inline(),
}


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline-button taps. Data is "field:value"."""
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    storage.register_chat(chat_id)

    field, _, value = query.data.partition(":")

    if field == "menu":
        if value == "filters":
            await query.edit_message_text(_filters_text(chat_id), reply_markup=_filters_inline())
        else:
            await query.edit_message_reply_markup(reply_markup=_MENUS[value](chat_id))
        return

    if field == "roomtype":
        # Toggle this type in the comma-separated set, then redraw the toggles.
        selected = _selected_room_types(chat_id)
        if value in selected:
            selected.discard(value)
        else:
            selected.add(value)
        ordered = ",".join(t for t in ROOM_TYPES if t in selected)
        storage.set_filter(chat_id, "room_type", ordered or None)
        await query.edit_message_reply_markup(reply_markup=_roomtype_inline(chat_id))
        return

    # Single-value filters: save, then return to the filters summary.
    if field == "maxprice":
        storage.set_filter(chat_id, "max_price", None if value == "any" else int(value))
    elif field == "bedrooms":
        storage.set_filter(chat_id, "bedrooms", None if value == "any" else int(value))
    elif field == "furnished":
        storage.set_filter(chat_id, "furnished", None if value == "any" else value)

    await query.edit_message_text(_filters_text(chat_id), reply_markup=_filters_inline())
