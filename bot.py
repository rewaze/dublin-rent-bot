"""Telegram handlers: welcome -> setup wizard -> running menu.

Flow:
  /start -> welcome text + inline button [⚙️ Set up search]
            tapping it starts the setup wizard.
  wizard  -> 4 steps, all driven by the persistent BOTTOM (reply) keyboard:
               1. max price      (single-select preset)
               2. bedrooms       (multi-select, checkmarks + Done)
               3. room type      (multi-select, checkmarks + Done)
               4. furnished      (single-select)
             then a summary message + inline [✅ Confirm].
  /menu   -> bottom keyboard: [Filters] [Seen] [Favourites]
               Filters -> [Change criteria] [⏸ Pause / ▶️ Resume] [Back]
               Seen    -> recent viewed list
               Favourites -> placeholder

Wizard state lives in context.user_data["wizard"] = {"step": str, "answers": {}}.
While the wizard is active, bottom-keyboard taps arrive as text and are routed
as wizard answers; otherwise they are routed as menu actions.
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
MAXPRICE_PRESETS = [1500, 2000, 2500, 3000]
BEDROOM_PRESETS = [1, 2, 3, 4]

# --- Wizard step names ---
STEP_PRICE = "price"
STEP_BEDROOMS = "bedrooms"
STEP_ROOMTYPE = "roomtype"
STEP_FURNISHED = "furnished"

# --- Reply-button labels (menu) ---
BTN_FILTERS = "⚙️ Filters"
BTN_SEEN = "👁 Seen"
BTN_FAVOURITES = "⭐ Favourites"
BTN_CHANGE = "✏️ Change criteria"
BTN_PAUSE = "⏸ Pause"
BTN_RESUME = "▶️ Resume"
BTN_BACK = "« Back"

# --- Reply-button labels (wizard controls) ---
BTN_ANY = "Any"
BTN_DONE = "✅ Done"
BTN_FURNISHED = "Furnished"
BTN_UNFURNISHED = "Unfurnished"

WELCOME_TEXT = (
    "👋 Hi! I watch Daft.ie for new rental listings in Dublin "
    "and send you the ones that match your filters.\n\n"
    "Let's set up your search — I'll ask a couple of questions."
)


# =========================== keyboards ===========================

def _welcome_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("⚙️ Set up search", callback_data="wizard:start")]]
    )


def _reply_rows(rows) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def _price_keyboard() -> ReplyKeyboardMarkup:
    presets = [KeyboardButton(f"€{p}") for p in MAXPRICE_PRESETS]
    rows = [presets[i:i + 2] for i in range(0, len(presets), 2)]
    rows.append([KeyboardButton(BTN_ANY)])
    return _reply_rows(rows)


def _multi_keyboard(options: list[str], selected: set[str]) -> ReplyKeyboardMarkup:
    """Multi-select bottom keyboard: each option shows ✅ when chosen, + Done.

    Labels sent back are the raw option text (no checkmark); _match_option maps
    a tapped label back to its option.
    """
    buttons = [KeyboardButton(_multi_label(o, o in selected)) for o in options]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([KeyboardButton(BTN_DONE)])
    return _reply_rows(rows)


def _multi_label(option: str, chosen: bool) -> str:
    return f"✅ {option}" if chosen else option


def _match_option(text: str, options: list[str]) -> str | None:
    """Map a tapped multi-select label (with or without ✅) back to its option."""
    stripped = text.replace("✅", "").strip()
    for o in options:
        if o == stripped:
            return o
    return None


def _furnished_keyboard() -> ReplyKeyboardMarkup:
    return _reply_rows([
        [KeyboardButton(BTN_FURNISHED), KeyboardButton(BTN_UNFURNISHED)],
        [KeyboardButton(BTN_ANY)],
    ])


def _confirm_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✅ Confirm", callback_data="wizard:confirm")]]
    )


def _menu_keyboard() -> ReplyKeyboardMarkup:
    return _reply_rows([
        [KeyboardButton(BTN_FILTERS)],
        [KeyboardButton(BTN_SEEN), KeyboardButton(BTN_FAVOURITES)],
    ])


def _filters_submenu_keyboard(chat_id: int) -> ReplyKeyboardMarkup:
    paused = bool(storage.get_filters(chat_id).get("paused"))
    toggle = BTN_RESUME if paused else BTN_PAUSE
    return _reply_rows([
        [KeyboardButton(BTN_CHANGE)],
        [KeyboardButton(toggle)],
        [KeyboardButton(BTN_BACK)],
    ])


# =========================== summaries ===========================

def _fmt(value, any_label: str = "any") -> str:
    return str(value) if value else any_label


def _filters_summary(chat_id: int) -> str:
    f = storage.get_filters(chat_id)
    price = f"€{f['max_price']}" if f["max_price"] else "any"
    status = "⏸ paused" if f.get("paused") else "▶️ active"
    return (
        "Your filters:\n"
        f"• Max price: {price}\n"
        f"• Bedrooms: {_fmt(f['bedrooms'])}\n"
        f"• Property type: {_fmt(f['room_type'])}\n"
        f"• Furnished: {_fmt(f['furnished'])}\n\n"
        f"Search: {status}"
    )


# =========================== viewed list ===========================

VIEWED_LIMIT = 15
_BUTTON_MAXLEN = 40


def _area_from_title(title: str) -> str:
    """Best-effort area from the Daft title's comma-separated parts."""
    parts = [p.strip() for p in (title or "").split(",") if p.strip()]
    if not parts:
        return ""
    last = parts[-1]
    if last.lower() in {"co. dublin", "dublin"} and len(parts) >= 2:
        return parts[-2]
    return last


def _short_price(price: str) -> str:
    """'From €2,400 per month' -> '€2400'."""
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
    """(text, InlineKeyboardMarkup|None) of this chat's recent listings."""
    rows = [r for r in storage.get_recent_seen(chat_id, days=days) if r.get("url")]
    if not rows:
        return (f"No listings in the last {days} days yet.", None)
    rows = rows[:VIEWED_LIMIT]
    buttons = [
        [InlineKeyboardButton(_button_label(i, r), url=r["url"])]
        for i, r in enumerate(rows, start=1)
    ]
    return (f"Shown in the last {days} days (tap to open on Daft):",
            InlineKeyboardMarkup(buttons))


# =========================== command handlers ===========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    storage.register_chat(update.effective_chat.id)
    context.user_data.pop("wizard", None)
    await update.message.reply_text(WELCOME_TEXT, reply_markup=_welcome_inline())


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    storage.register_chat(update.effective_chat.id)
    context.user_data.pop("wizard", None)
    await update.message.reply_text("Main menu:", reply_markup=_menu_keyboard())


# =========================== wizard engine ===========================

async def _ask_price(update, context) -> None:
    context.user_data["wizard"] = {"step": STEP_PRICE, "answers": {}}
    await update.effective_message.reply_text(
        "💶 What's your max rent per month (€)?",
        reply_markup=_price_keyboard(),
    )


async def _ask_bedrooms(update, context) -> None:
    wiz = context.user_data["wizard"]
    wiz["step"] = STEP_BEDROOMS
    wiz.setdefault("bedrooms_sel", set())
    opts = [str(n) for n in BEDROOM_PRESETS]
    await update.effective_message.reply_text(
        "🛏 How many bedrooms? Pick one or more, then tap Done.",
        reply_markup=_multi_keyboard(opts, wiz["bedrooms_sel"]),
    )


async def _ask_roomtype(update, context) -> None:
    wiz = context.user_data["wizard"]
    wiz["step"] = STEP_ROOMTYPE
    wiz.setdefault("roomtype_sel", set())
    await update.effective_message.reply_text(
        "🏠 What property type? Pick one or more, then tap Done.",
        reply_markup=_multi_keyboard(ROOM_TYPES, wiz["roomtype_sel"]),
    )


async def _ask_furnished(update, context) -> None:
    context.user_data["wizard"]["step"] = STEP_FURNISHED
    await update.effective_message.reply_text(
        "🛋 Do you need it furnished?",
        reply_markup=_furnished_keyboard(),
    )


async def _finish_wizard(update, context) -> None:
    """Persist collected answers and show the confirm summary."""
    chat_id = update.effective_chat.id
    wiz = context.user_data["wizard"]
    answers = wiz["answers"]

    storage.set_filter(chat_id, "max_price", answers.get("max_price"))
    beds = sorted(int(n) for n in wiz.get("bedrooms_sel", set()))
    storage.set_filter(chat_id, "bedrooms", ",".join(str(n) for n in beds) or None)
    types = [t for t in ROOM_TYPES if t in wiz.get("roomtype_sel", set())]
    storage.set_filter(chat_id, "room_type", ",".join(types) or None)
    storage.set_filter(chat_id, "furnished", answers.get("furnished"))

    await update.effective_message.reply_text(
        _filters_summary(chat_id),
        reply_markup=_confirm_inline(),
    )


# =========================== text router ===========================

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Route bottom-keyboard taps (they arrive as plain text)."""
    chat_id = update.effective_chat.id
    storage.register_chat(chat_id)
    text = update.message.text

    if context.user_data.get("wizard"):
        await _handle_wizard_text(update, context, text)
        return

    await _handle_menu_text(update, context, text)


async def _handle_wizard_text(update, context, text: str) -> None:
    wiz = context.user_data["wizard"]
    step = wiz["step"]

    if step == STEP_PRICE:
        if text == BTN_ANY:
            wiz["answers"]["max_price"] = None
        elif text.startswith("€") and text[1:].isdigit():
            wiz["answers"]["max_price"] = int(text[1:])
        else:
            return  # ignore stray text
        await _ask_bedrooms(update, context)
        return

    if step == STEP_BEDROOMS:
        if text == BTN_DONE:
            await _ask_roomtype(update, context)
            return
        opts = [str(n) for n in BEDROOM_PRESETS]
        chosen = _match_option(text, opts)
        if chosen is None:
            return
        _toggle(wiz["bedrooms_sel"], chosen)
        await update.message.reply_text(
            "Bedroom selection updated. More? Otherwise tap Done.",
            reply_markup=_multi_keyboard(opts, wiz["bedrooms_sel"]),
        )
        return

    if step == STEP_ROOMTYPE:
        if text == BTN_DONE:
            await _ask_furnished(update, context)
            return
        chosen = _match_option(text, ROOM_TYPES)
        if chosen is None:
            return
        _toggle(wiz["roomtype_sel"], chosen)
        await update.message.reply_text(
            "Property type updated. More? Otherwise tap Done.",
            reply_markup=_multi_keyboard(ROOM_TYPES, wiz["roomtype_sel"]),
        )
        return

    if step == STEP_FURNISHED:
        if text == BTN_FURNISHED:
            wiz["answers"]["furnished"] = "furnished"
        elif text == BTN_UNFURNISHED:
            wiz["answers"]["furnished"] = "unfurnished"
        elif text == BTN_ANY:
            wiz["answers"]["furnished"] = None
        else:
            return
        await _finish_wizard(update, context)
        return


def _toggle(selected: set, value) -> None:
    if value in selected:
        selected.discard(value)
    else:
        selected.add(value)


async def _handle_menu_text(update, context, text: str) -> None:
    chat_id = update.effective_chat.id

    if text == BTN_FILTERS:
        await update.message.reply_text(
            _filters_summary(chat_id),
            reply_markup=_filters_submenu_keyboard(chat_id),
        )
    elif text == BTN_CHANGE:
        await _ask_price(update, context)
    elif text == BTN_PAUSE:
        storage.set_filter(chat_id, "paused", 1)
        await update.message.reply_text(
            "⏸ Search paused. You won't get new listings until you resume.",
            reply_markup=_filters_submenu_keyboard(chat_id),
        )
    elif text == BTN_RESUME:
        storage.set_filter(chat_id, "paused", 0)
        await update.message.reply_text(
            "▶️ Search resumed.",
            reply_markup=_filters_submenu_keyboard(chat_id),
        )
    elif text == BTN_BACK:
        await update.message.reply_text("Main menu:", reply_markup=_menu_keyboard())
    elif text == BTN_SEEN:
        msg, keyboard = _viewed_keyboard(chat_id)
        await update.message.reply_text(msg, reply_markup=keyboard)
    elif text == BTN_FAVOURITES:
        await update.message.reply_text(
            "⭐ Favourites\n\nUnder construction — saving listings is coming later."
        )
    # anything else: ignore free text


# =========================== inline callbacks ===========================

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    storage.register_chat(chat_id)

    field, _, value = query.data.partition(":")
    if field != "wizard":
        return

    if value == "start":
        # Drop the welcome inline button so it can't be tapped twice.
        await query.edit_message_reply_markup(reply_markup=None)
        await _ask_price(update, context)
    elif value == "confirm":
        await query.edit_message_reply_markup(reply_markup=None)
        context.user_data.pop("wizard", None)
        storage.set_filter(chat_id, "paused", 0)  # activate the search
        await query.message.reply_text(
            "✅ Search is set up! I'll send you matching listings.\n"
            "Open the menu with /menu",
            reply_markup=_menu_keyboard(),
        )
