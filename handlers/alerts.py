from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import (
    BTN_ALERTS,
    BTN_CONVERTER,
    BTN_MARKET,
    BTN_PORTFOLIO,
    BTN_SETTINGS,
    BTN_WATCHLIST,
    SUPPORTED_ASSETS,
)
from database import (
    create_alert,
    delete_alert,
    get_user_alerts,
    get_user_currency,
    upsert_user,
)
from keyboards import (
    get_alert_assets_keyboard,
    get_alert_cancel_keyboard,
    get_alert_condition_keyboard,
    get_alert_delete_keyboard,
    get_alerts_keyboard,
)
from services.market_api import market_service
from utils import format_money

AL_SELECT_ASSET, AL_SELECT_CONDITION, AL_ENTER_TARGET = range(3)

_MENU_TEXTS = [
    BTN_MARKET,
    BTN_CONVERTER,
    BTN_WATCHLIST,
    BTN_PORTFOLIO,
    BTN_ALERTS,
    BTN_SETTINGS,
]


async def _build_alerts_text(user_id: int) -> tuple[str, bool]:
    """Собирает список активных и недавно сработавших алертов пользователя."""
    active_alerts = await get_user_alerts(user_id, active_only=True)
    all_alerts = await get_user_alerts(user_id, active_only=False)
    triggered = [a for a in all_alerts if a["is_active"] == 0][:3]

    if not active_alerts and not triggered:
        text = (
            "🔔 <b>Ценовые алерты</b>\n\n"
            "У тебя пока нет активных уведомлений.\n"
            "Нажми <b>➕ Создать алерт</b>, чтобы бот сам написал тебе, "
            "когда нужная монета дойдёт до целевой цены."
        )
        return text, False

    lines = ["🔔 <b>Твои ценовые алерты</b>\n"]

    if active_alerts:
        lines.append("<b>Активные (проверяются каждую минуту):</b>")
        for al in active_alerts:
            emoji = "📈" if al["condition"] == "above" else "📉"
            sign = "≥" if al["condition"] == "above" else "≤"
            price_txt = format_money(float(al["target_price"]), al["currency"])
            lines.append(
                f"• <code>#{al['id']}</code> | {emoji} <b>{al['asset_symbol']}</b> {sign} <b>{price_txt}</b>"
            )
    else:
        lines.append("<i>Активных алертов сейчас нет.</i>")

    if triggered:
        lines.append("\n<b>Недавно сработали:</b>")
        for al in triggered:
            sign = "≥" if al["condition"] == "above" else "≤"
            price_txt = format_money(float(al["target_price"]), al["currency"])
            lines.append(f"• ✅ <b>{al['asset_symbol']}</b> {sign} {price_txt}")

    return "\n".join(lines), bool(active_alerts)


async def open_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открывает раздел ценовых алертов."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    user = update.effective_user
    await upsert_user(user.id, user.username, user.first_name)

    text, has_alerts = await _build_alerts_text(user.id)
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_alerts_keyboard(has_alerts),
    )


async def handle_alerts_refresh(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Обновляет список алертов."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    try:
        text, has_alerts = await _build_alerts_text(update.effective_user.id)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_alerts_keyboard(has_alerts),
        )
        await query.answer("✅ Обновлено")
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Список актуален")
        else:
            raise


async def handle_alerts_delete_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Показывает список алертов для удаления."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    alerts = await get_user_alerts(update.effective_user.id, active_only=True)
    if not alerts:
        text, has_alerts = await _build_alerts_text(update.effective_user.id)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_alerts_keyboard(has_alerts),
        )
        return

    await query.edit_message_text(
        "🗑 <b>Удаление алерта</b>\n\nВыбери алерт, который хочешь удалить:",
        parse_mode=ParseMode.HTML,
        reply_markup=get_alert_delete_keyboard(alerts),
    )


async def handle_alert_delete_item(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Удаляет выбранный алерт."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    raw_id = query.data.replace("al_del_", "")
    if not raw_id.isdigit():
        return

    deleted = await delete_alert(int(raw_id), update.effective_user.id)
    text, has_alerts = await _build_alerts_text(update.effective_user.id)
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_alerts_keyboard(has_alerts),
    )
    await query.answer("🗑 Алерт удалён" if deleted else "Алерт не найден")


# ==================== ДИАЛОГ СОЗДАНИЯ АЛЕРТА ====================


async def _show_condition_step(
    query, user_id: int, symbol: str, context: ContextTypes.DEFAULT_TYPE
) -> int:
    currency = await get_user_currency(user_id)
    context.user_data["al_symbol"] = symbol
    context.user_data["al_currency"] = currency

    price_line = ""
    try:
        market = await market_service.get_market_data()
        cur_price = float(market[symbol]["prices"][currency])
        context.user_data["al_current_price"] = cur_price
        price_line = f"Текущая цена: <b>{format_money(cur_price, currency)}</b>\n\n"
    except Exception:
        context.user_data["al_current_price"] = 0.0

    await query.edit_message_text(
        f"🔔 <b>Новый алерт на {SUPPORTED_ASSETS[symbol]['name']} ({symbol})</b>\n\n"
        f"{price_line}"
        f"Когда прислать уведомление?",
        parse_mode=ParseMode.HTML,
        reply_markup=get_alert_condition_keyboard(),
    )
    return AL_SELECT_CONDITION


async def al_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 1: выбор монеты для алерта."""
    query = update.callback_query
    if not query:
        return ConversationHandler.END

    await query.answer()
    await query.edit_message_text(
        "🔔 <b>Создание ценового алерта</b>\n\n"
        "Шаг 1/3. Выбери монету, за ценой которой нужно следить:",
        parse_mode=ParseMode.HTML,
        reply_markup=get_alert_assets_keyboard(),
    )
    return AL_SELECT_ASSET


async def al_quick_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Быстрый старт создания алерта прямо из карточки монеты."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return ConversationHandler.END

    symbol = query.data.replace("al_quick_", "").upper()
    if symbol not in SUPPORTED_ASSETS:
        await query.answer("Монета не найдена", show_alert=True)
        return ConversationHandler.END

    await query.answer()
    return await _show_condition_step(
        query, update.effective_user.id, symbol, context
    )


async def al_select_asset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 2: выбор условия (выше/ниже)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return ConversationHandler.END

    symbol = query.data.replace("al_asset_", "").upper()
    if symbol not in SUPPORTED_ASSETS:
        await query.answer("Монета не найдена", show_alert=True)
        return AL_SELECT_ASSET

    await query.answer()
    return await _show_condition_step(
        query, update.effective_user.id, symbol, context
    )


async def al_select_condition(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Шаг 3: запрос целевой цены."""
    query = update.callback_query
    if not query or not query.data:
        return ConversationHandler.END

    condition = query.data.replace("al_cond_", "")
    if condition not in ("above", "below"):
        return AL_SELECT_CONDITION

    context.user_data["al_condition"] = condition
    symbol = context.user_data.get("al_symbol", "BTC")
    currency = context.user_data.get("al_currency", "USD")
    cur_price = float(context.user_data.get("al_current_price", 0.0))

    cond_label = "поднимется до (≥)" if condition == "above" else "опустится до (≤)"
    hint = (
        f"Сейчас стоит: <b>{format_money(cur_price, currency)}</b>\n"
        if cur_price > 0
        else ""
    )

    await query.answer()
    await query.edit_message_text(
        f"🔔 <b>{symbol}</b> — уведомить, когда цена {cond_label}\n\n"
        f"{hint}"
        f"Напиши целевую цену в <b>{currency}</b> одним числом 👇",
        parse_mode=ParseMode.HTML,
        reply_markup=get_alert_cancel_keyboard(),
    )
    return AL_ENTER_TARGET


async def al_enter_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Сохраняет алерт в базу данных."""
    if not update.message or not update.message.text or not update.effective_user:
        return AL_ENTER_TARGET

    raw = (
        update.message.text.strip()
        .replace(",", ".")
        .replace("$", "")
        .replace("₪", "")
        .replace("€", "")
    )
    try:
        target_price = float(raw)
        if target_price <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Введи положительное число (например: <code>98500</code> или <code>5.2</code>):",
            parse_mode=ParseMode.HTML,
            reply_markup=get_alert_cancel_keyboard(),
        )
        return AL_ENTER_TARGET

    symbol = context.user_data.pop("al_symbol", "BTC")
    condition = context.user_data.pop("al_condition", "above")
    currency = context.user_data.pop("al_currency", "USD")
    context.user_data.pop("al_current_price", None)

    user_id = update.effective_user.id
    alert_id = await create_alert(user_id, symbol, condition, target_price, currency)

    sign = "≥" if condition == "above" else "≤"
    list_text, has_alerts = await _build_alerts_text(user_id)

    await update.message.reply_text(
        f"✅ <b>Алерт #{alert_id} создан:</b> {symbol} {sign} {format_money(target_price, currency)}\n\n"
        f"{list_text}",
        parse_mode=ParseMode.HTML,
        reply_markup=get_alerts_keyboard(has_alerts),
    )
    return ConversationHandler.END


async def al_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отменяет создание алерта."""
    context.user_data.pop("al_symbol", None)
    context.user_data.pop("al_condition", None)
    context.user_data.pop("al_currency", None)
    context.user_data.pop("al_current_price", None)

    if update.callback_query and update.effective_user:
        await update.callback_query.answer("Отменено")
        text, has_alerts = await _build_alerts_text(update.effective_user.id)
        await update.callback_query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_alerts_keyboard(has_alerts),
        )
    elif update.message:
        await update.message.reply_text("✖️ Создание алерта отменено.")

    return ConversationHandler.END


async def al_cancel_on_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Закрывает диалог при нажатии кнопки главного меню."""
    context.user_data.pop("al_symbol", None)
    context.user_data.pop("al_condition", None)
    context.user_data.pop("al_currency", None)
    context.user_data.pop("al_current_price", None)
    if update.message:
        await update.message.reply_text(
            "✖️ Создание алерта отменено. Нажми нужный раздел меню ещё раз."
        )
    return ConversationHandler.END


def build_alerts_conversation_handler() -> ConversationHandler:
    """Собирает ConversationHandler для создания ценовых алертов."""
    text_filter = filters.TEXT & ~filters.COMMAND & ~filters.Text(_MENU_TEXTS)
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(al_add_start, pattern=r"^al_add_start$"),
            CallbackQueryHandler(al_quick_start, pattern=r"^al_quick_"),
        ],
        states={
            AL_SELECT_ASSET: [
                CallbackQueryHandler(al_select_asset, pattern=r"^al_asset_"),
            ],
            AL_SELECT_CONDITION: [
                CallbackQueryHandler(al_select_condition, pattern=r"^al_cond_"),
            ],
            AL_ENTER_TARGET: [
                MessageHandler(text_filter, al_enter_target),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(al_cancel, pattern=r"^al_cancel$"),
            CommandHandler("cancel", al_cancel),
            MessageHandler(filters.Text(_MENU_TEXTS), al_cancel_on_menu),
        ],
        allow_reentry=True,
    )