from telegram import InputMediaPhoto, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from config import SUPPORTED_ASSETS
from database import get_user_currency, is_in_watchlist, toggle_watchlist, upsert_user
from keyboards import (
    get_chart_keyboard,
    get_coin_detail_keyboard,
    get_market_overview_keyboard,
)
from services.chart_service import generate_price_chart
from services.market_api import market_service
from utils import format_change_pct, format_compact_money, format_money


async def _send_or_edit_text(query, text: str, reply_markup) -> None:
    """Безопасно переходит из фото-графика обратно в текстовое сообщение."""
    if query.message and query.message.photo:
        await query.message.delete()
        await query.message.chat.send_message(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )
    else:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )


async def _build_market_overview_text(currency: str, force_refresh: bool = False) -> str:
    """Собирает текст общего обзора рынка и курсов валют."""
    crypto = await market_service.get_market_data(force_refresh=force_refresh)
    fx = await market_service.get_fx_rates(force_refresh=force_refresh)

    lines = [
        f"📈 <b>Рынок в реальном времени</b> <i>({currency})</i>\n",
    ]

    for symbol, meta in SUPPORTED_ASSETS.items():
        item = crypto.get(symbol)
        if not item:
            continue
        price = item["prices"].get(currency, 0.0)
        change = item["changes_24h"].get(currency)
        lines.append(
            f"• <b>{symbol}</b> ({meta['name']}): "
            f"<b>{format_money(price, currency)}</b> | {format_change_pct(change)}"
        )

    lines.append("\n💵 <b>Курсы валют (к 1 USD):</b>")
    lines.append(f"• 1 USD = ₪{fx.get('ILS', 0):.2f} ILS | €{fx.get('EUR', 0):.2f} EUR")
    lines.append(f"\n🕒 <i>Обновлено: {market_service.get_cache_age_text()}</i>")
    lines.append("👇 Выбери монету для подробной карточки:")
    return "\n".join(lines)


async def _build_coin_detail_text(symbol: str, currency: str) -> str:
    """Собирает подробную карточку конкретной монеты."""
    crypto = await market_service.get_market_data()
    item = crypto.get(symbol)
    if not item:
        return "⚠️ Данные по этой монете временно недоступны."

    price = item["prices"].get(currency, 0.0)
    price_usd = item["prices"].get("USD", 0.0)
    change = item["changes_24h"].get(currency)
    vol = item["volumes_24h"].get(currency)
    mcap = item["market_caps"].get(currency)

    usd_line = (
        f"\n💵 В долларах: <b>{format_money(price_usd, 'USD')}</b>"
        if currency != "USD"
        else ""
    )

    return (
        f"🪙 <b>{item['name']} ({symbol})</b>\n\n"
        f"💰 Текущая цена: <b>{format_money(price, currency)}</b>{usd_line}\n"
        f"📊 Изменение 24ч: {format_change_pct(change)}\n"
        f"🔄 Объём 24ч: <b>{format_compact_money(vol, currency)}</b>\n"
        f"🏛 Капитализация: <b>{format_compact_money(mcap, currency)}</b>\n\n"
        f"🕒 <i>Кэш: {market_service.get_cache_age_text()}</i>"
    )


async def open_market(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает обзор рынка при нажатии кнопки меню."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    user = update.effective_user
    await upsert_user(user.id, user.username, user.first_name)
    currency = await get_user_currency(user.id)

    wait_msg = await update.message.reply_text("⏳ Загружаю свежие котировки...")
    try:
        text = await _build_market_overview_text(currency)
        await wait_msg.edit_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_market_overview_keyboard(),
        )
    except Exception as exc:
        await wait_msg.edit_text(f"⚠️ {exc}")


async def handle_market_list(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Возвращает пользователя к общему списку монет."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    currency = await get_user_currency(update.effective_user.id)
    try:
        text = await _build_market_overview_text(currency)
        await _send_or_edit_text(query, text, get_market_overview_keyboard())
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise
    except Exception as exc:
        await query.answer(str(exc), show_alert=True)


async def handle_market_refresh(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Принудительно обновляет курсы рынка."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    currency = await get_user_currency(update.effective_user.id)
    try:
        text = await _build_market_overview_text(currency, force_refresh=True)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_market_overview_keyboard(),
        )
        await query.answer("✅ Курсы обновлены")
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Данные уже актуальны")
        else:
            raise
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


async def handle_coin_detail(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Открывает карточку выбранной монеты."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    symbol = query.data.replace("mkt_coin_", "").upper()
    if symbol not in SUPPORTED_ASSETS:
        await query.answer("Монета не найдена", show_alert=True)
        return

    user_id = update.effective_user.id
    currency = await get_user_currency(user_id)
    in_fav = await is_in_watchlist(user_id, symbol)

    try:
        text = await _build_coin_detail_text(symbol, currency)
        await _send_or_edit_text(query, text, get_coin_detail_keyboard(symbol, in_fav))
        await query.answer()
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Курс не изменился")
        else:
            raise
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


async def handle_coin_chart(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Строит и показывает график монеты за выбранный период (1 / 7 / 30 дней)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    parts = query.data.split("_")
    # Формат: mkt_chart_BTC_7
    if len(parts) != 4:
        return

    symbol = parts[2].upper()
    days = int(parts[3])
    if symbol not in SUPPORTED_ASSETS or days not in (1, 7, 30):
        await query.answer("Некорректные параметры графика", show_alert=True)
        return

    await query.answer("⏳ Строю график...")
    currency = await get_user_currency(update.effective_user.id)

    try:
        points = await market_service.get_price_history(symbol, currency, days)
        chart_buf = await generate_price_chart(symbol, currency, days, points)

        first_p = points[0][1]
        last_p = points[-1][1]
        min_p = min(p for _, p in points)
        max_p = max(p for _, p in points)
        change = ((last_p - first_p) / first_p * 100) if first_p else 0.0
        period_name = "24 часа" if days == 1 else f"{days} дней"

        caption = (
            f"📉 <b>{SUPPORTED_ASSETS[symbol]['name']} ({symbol}) — {period_name}</b>\n\n"
            f"💰 Текущая: <b>{format_money(last_p, currency)}</b> ({format_change_pct(change)})\n"
            f"⬇️ Минимум: <b>{format_money(min_p, currency)}</b>\n"
            f"⬆️ Максимум: <b>{format_money(max_p, currency)}</b>"
        )
        markup = get_chart_keyboard(symbol, days)

        if query.message and query.message.photo:
            await query.edit_message_media(
                media=InputMediaPhoto(
                    media=chart_buf,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                ),
                reply_markup=markup,
            )
        elif query.message:
            await query.message.delete()
            await query.message.chat.send_photo(
                photo=chart_buf,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
    except Exception as exc:
        await query.answer(f"Не удалось построить график: {exc}", show_alert=True)


async def handle_toggle_watchlist_from_card(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Добавляет или удаляет монету из избранного прямо в карточке."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    symbol = query.data.replace("mkt_fav_", "").upper()
    if symbol not in SUPPORTED_ASSETS:
        await query.answer("Монета не найдена", show_alert=True)
        return

    user_id = update.effective_user.id
    added = await toggle_watchlist(user_id, symbol)
    currency = await get_user_currency(user_id)
    text = await _build_coin_detail_text(symbol, currency)

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_coin_detail_keyboard(symbol, added),
    )
    await query.answer("⭐ Добавлено в избранное" if added else "Убрано из избранного")