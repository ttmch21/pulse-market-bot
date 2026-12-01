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
    add_or_update_portfolio_item,
    delete_portfolio_item,
    get_portfolio,
    get_user_currency,
    get_watchlist,
    upsert_user,
)
from keyboards import (
    get_portfolio_assets_keyboard,
    get_portfolio_cancel_keyboard,
    get_portfolio_delete_keyboard,
    get_portfolio_keyboard,
    get_portfolio_price_keyboard,
    get_watchlist_keyboard,
)
from services.market_api import market_service
from utils import (
    calculate_portfolio_summary,
    format_change_pct,
    format_money,
    format_signed_money,
)

SELECT_ASSET, ENTER_AMOUNT, ENTER_BUY_PRICE = range(3)

_MENU_TEXTS = [
    BTN_MARKET,
    BTN_CONVERTER,
    BTN_WATCHLIST,
    BTN_PORTFOLIO,
    BTN_ALERTS,
    BTN_SETTINGS,
]


# ==================== ИЗБРАННОЕ (WATCHLIST) ====================


async def _build_watchlist_text(user_id: int) -> tuple[str, list[str]]:
    symbols = await get_watchlist(user_id)
    if not symbols:
        text = (
            "⭐ <b>Избранное (Watchlist)</b>\n\n"
            "У тебя пока нет отслеживаемых монет.\n"
            "Открой <b>📈 Рынок и курсы</b>, выбери монету и нажми <b>⭐ В избранное</b>!"
        )
        return text, []

    currency = await get_user_currency(user_id)
    crypto = await market_service.get_market_data()

    lines = [f"⭐ <b>Твоё избранное</b> <i>({currency})</i>\n"]
    for sym in symbols:
        item = crypto.get(sym)
        if not item:
            continue
        price = item["prices"].get(currency, 0.0)
        change = item["changes_24h"].get(currency)
        lines.append(
            f"• <b>{sym}</b> ({item['name']}): "
            f"<b>{format_money(price, currency)}</b> | {format_change_pct(change)}"
        )

    lines.append("\n👇 Нажми на монету, чтобы открыть карточку или график:")
    return "\n".join(lines), symbols


async def open_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открывает список избранных монет."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    user = update.effective_user
    await upsert_user(user.id, user.username, user.first_name)

    try:
        text, symbols = await _build_watchlist_text(user.id)
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_watchlist_keyboard(symbols),
        )
    except Exception as exc:
        await update.message.reply_text(f"⚠️ Не удалось загрузить избранное: {exc}")


async def handle_watchlist_refresh(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Обновляет курсы в разделе Избранное."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    try:
        text, symbols = await _build_watchlist_text(update.effective_user.id)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_watchlist_keyboard(symbols),
        )
        await query.answer("✅ Обновлено")
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Курсы пока не изменились")
        else:
            raise
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


# ==================== ПОРТФЕЛЬ И P&L ====================


async def _build_portfolio_text(user_id: int) -> tuple[str, bool]:
    items = await get_portfolio(user_id)
    if not items:
        text = (
            "💼 <b>Твой инвестиционный портфель</b>\n\n"
            "Портфель пока пуст.\n"
            "Нажми <b>➕ Добавить / докупить актив</b>, чтобы отслеживать "
            "стоимость активов и прибыль/убыток (P&amp;L) в реальном времени."
        )
        return text, False

    currency = await get_user_currency(user_id)
    market_data = await market_service.get_market_data()
    fx_rates = await market_service.get_fx_rates()

    summary = calculate_portfolio_summary(items, market_data, fx_rates, currency)
    total_pnl = summary["total_pnl"]
    total_pct = summary["total_pnl_pct"]
    pnl_emoji = "🟢" if total_pnl >= 0 else "🔴"

    lines = [
        f"💼 <b>Твой портфель</b> <i>({currency})</i>\n",
        f"💰 Текущая стоимость: <b>{format_money(summary['total_current'], currency)}</b>",
        f"📥 Вложено: <b>{format_money(summary['total_invested'], currency)}</b>",
        f"{pnl_emoji} Общий P&amp;L: <b>{format_signed_money(total_pnl, currency)} "
        f"({'+' if total_pct >= 0 else ''}{total_pct:.2f}%)</b>\n",
        "<b>Активы:</b>",
    ]

    for pos in summary["positions"]:
        pos_emoji = "🟢" if pos["pnl_value"] >= 0 else "🔴"
        amt_str = f"{pos['amount']:g}"
        lines.append(
            f"• <b>{pos['symbol']}</b> × {amt_str} "
            f"(ср. {format_money(pos['avg_buy_price'], currency)})\n"
            f"   Цена: {format_money(pos['current_price'], currency)} → "
            f"<b>{format_money(pos['current_value'], currency)}</b>\n"
            f"   {pos_emoji} {format_signed_money(pos['pnl_value'], currency)} "
            f"({'+' if pos['pnl_pct'] >= 0 else ''}{pos['pnl_pct']:.2f}%)"
        )

    return "\n".join(lines), True


async def open_portfolio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открывает экран портфеля с расчётом P&L."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    user = update.effective_user
    await upsert_user(user.id, user.username, user.first_name)

    wait_msg = await update.message.reply_text("⏳ Считаю стоимость портфеля...")
    try:
        text, has_items = await _build_portfolio_text(user.id)
        await wait_msg.edit_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_keyboard(has_items),
        )
    except Exception as exc:
        await wait_msg.edit_text(f"⚠️ Не удалось рассчитать портфель: {exc}")


async def handle_portfolio_refresh(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Обновляет расчёт P&L портфеля."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    try:
        text, has_items = await _build_portfolio_text(update.effective_user.id)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_keyboard(has_items),
        )
        await query.answer("✅ Портфель обновлён")
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Изменений пока нет")
        else:
            raise
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


async def handle_portfolio_delete_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Показывает список активов для удаления."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    items = await get_portfolio(update.effective_user.id)
    if not items:
        text, has_items = await _build_portfolio_text(update.effective_user.id)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_keyboard(has_items),
        )
        return

    symbols = [item["asset_symbol"] for item in items]
    await query.edit_message_text(
        "🗑 <b>Удаление актива из портфеля</b>\n\nВыбери позицию для удаления:",
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_delete_keyboard(symbols),
    )


async def handle_portfolio_delete_item(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Удаляет выбранный актив из портфеля."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    symbol = query.data.replace("pf_del_", "").upper()
    user_id = update.effective_user.id
    deleted = await delete_portfolio_item(user_id, symbol)

    text, has_items = await _build_portfolio_text(user_id)
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_keyboard(has_items),
    )
    await query.answer(f"🗑 {symbol} удалён" if deleted else "Позиция не найдена")


# ==================== ДИАЛОГ ДОБАВЛЕНИЯ АКТИВА ====================


async def pf_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 1: выбор монеты для добавления в портфель."""
    query = update.callback_query
    if not query:
        return ConversationHandler.END

    await query.answer()
    await query.edit_message_text(
        "➕ <b>Добавление актива в портфель</b>\n\n"
        "Шаг 1/3. Выбери монету (если она уже есть в портфеле, бот автоматически пересчитает среднюю цену покупки):",
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_assets_keyboard(),
    )
    return SELECT_ASSET


async def pf_select_asset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 2: запрос количества монет."""
    query = update.callback_query
    if not query or not query.data:
        return ConversationHandler.END

    symbol = query.data.replace("pf_asset_", "").upper()
    if symbol not in SUPPORTED_ASSETS:
        await query.answer("Монета не найдена", show_alert=True)
        return SELECT_ASSET

    context.user_data["pf_symbol"] = symbol
    await query.answer()
    await query.edit_message_text(
        f"🪙 Выбрано: <b>{SUPPORTED_ASSETS[symbol]['name']} ({symbol})</b>\n\n"
        f"Шаг 2/3. Напиши <b>количество {symbol}</b>, которое ты купил(а)\n"
        f"<i>Например: 0.25 или 150</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_cancel_keyboard(),
    )
    return ENTER_AMOUNT


async def pf_enter_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Шаг 3: валидация количества и запрос цены покупки в USD."""
    if not update.message or not update.message.text:
        return ENTER_AMOUNT

    raw = update.message.text.strip().replace(",", ".")
    try:
        amount = float(raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Введи положительное число (например: <code>0.5</code> или <code>100</code>):",
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_cancel_keyboard(),
        )
        return ENTER_AMOUNT

    symbol = context.user_data.get("pf_symbol", "BTC")
    context.user_data["pf_amount"] = amount

    market_price_usd = 0.0
    try:
        market = await market_service.get_market_data()
        market_price_usd = float(market[symbol]["prices"]["USD"])
    except Exception:
        pass

    context.user_data["pf_market_usd"] = market_price_usd

    hint = (
        f"Текущая рыночная цена: <b>${market_price_usd:,.2f}</b>.\n"
        if market_price_usd > 0
        else ""
    )

    reply_markup = (
        get_portfolio_price_keyboard(market_price_usd)
        if market_price_usd > 0
        else get_portfolio_cancel_keyboard()
    )

    await update.message.reply_text(
        f"✅ Количество: <b>{amount:g} {symbol}</b>\n\n"
        f"Шаг 3/3. Введи <b>цену покупки за 1 {symbol} в USD ($)</b>\n"
        f"{hint}<i>Например: 65000 (или нажми кнопку ниже)</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=reply_markup,
    )
    return ENTER_BUY_PRICE


async def _save_portfolio_position(
    user_id: int, context: ContextTypes.DEFAULT_TYPE, buy_price_usd: float
) -> tuple[str, bool]:
    symbol = context.user_data.pop("pf_symbol")
    amount = context.user_data.pop("pf_amount")
    context.user_data.pop("pf_market_usd", None)

    await add_or_update_portfolio_item(user_id, symbol, amount, buy_price_usd)
    return await _build_portfolio_text(user_id)


async def pf_price_from_market(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Сохраняет покупку по текущей рыночной цене."""
    query = update.callback_query
    if not query or not update.effective_user:
        return ConversationHandler.END

    market_usd = float(context.user_data.get("pf_market_usd", 0.0))
    if market_usd <= 0:
        await query.answer("Не удалось получить текущую цену", show_alert=True)
        return ENTER_BUY_PRICE

    await query.answer("✅ Сохраняю позицию...")
    text, has_items = await _save_portfolio_position(
        update.effective_user.id, context, market_usd
    )
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_keyboard(has_items),
    )
    return ConversationHandler.END


async def pf_enter_buy_price(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Валидация введённой цены покупки и сохранение позиции."""
    if not update.message or not update.message.text or not update.effective_user:
        return ENTER_BUY_PRICE

    raw = update.message.text.strip().replace(",", ".").replace("$", "")
    try:
        price_usd = float(raw)
        if price_usd <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Введи положительную цену в долларах (например: <code>62500</code>):",
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_cancel_keyboard(),
        )
        return ENTER_BUY_PRICE

    text, has_items = await _save_portfolio_position(
        update.effective_user.id, context, price_usd
    )
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_portfolio_keyboard(has_items),
    )
    return ConversationHandler.END


async def pf_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отмена добавления актива по кнопке или /cancel."""
    context.user_data.pop("pf_symbol", None)
    context.user_data.pop("pf_amount", None)
    context.user_data.pop("pf_market_usd", None)

    if update.callback_query and update.effective_user:
        await update.callback_query.answer("Отменено")
        text, has_items = await _build_portfolio_text(update.effective_user.id)
        await update.callback_query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_portfolio_keyboard(has_items),
        )
    elif update.message:
        await update.message.reply_text("✖️ Добавление актива отменено.")

    return ConversationHandler.END


async def pf_cancel_on_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Корректно закрывает диалог, если пользователь нажал кнопку главного меню."""
    context.user_data.pop("pf_symbol", None)
    context.user_data.pop("pf_amount", None)
    context.user_data.pop("pf_market_usd", None)
    if update.message:
        await update.message.reply_text(
            "✖️ Добавление актива отменено. Нажми нужный раздел меню ещё раз."
        )
    return ConversationHandler.END


def build_portfolio_conversation_handler() -> ConversationHandler:
    """Собирает ConversationHandler для добавления актива в портфель."""
    text_filter = filters.TEXT & ~filters.COMMAND & ~filters.Text(_MENU_TEXTS)
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(pf_add_start, pattern=r"^pf_add_start$"),
        ],
        states={
            SELECT_ASSET: [
                CallbackQueryHandler(pf_select_asset, pattern=r"^pf_asset_"),
            ],
            ENTER_AMOUNT: [
                MessageHandler(text_filter, pf_enter_amount),
            ],
            ENTER_BUY_PRICE: [
                CallbackQueryHandler(pf_price_from_market, pattern=r"^pf_price_market$"),
                MessageHandler(text_filter, pf_enter_buy_price),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(pf_cancel, pattern=r"^pf_cancel$"),
            CommandHandler("cancel", pf_cancel),
            MessageHandler(filters.Text(_MENU_TEXTS), pf_cancel_on_menu),
        ],
        allow_reentry=True,
    )