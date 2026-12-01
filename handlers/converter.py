import re
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from config import FIAT_CURRENCIES, SUPPORTED_ASSETS
from keyboards import get_converter_keyboard
from services.market_api import market_service
from utils import format_money

_CONVERTER_PATTERN = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s+([a-zA-Z]{2,5})\s*(?:to|in|в|->)?\s*([a-zA-Z]{2,5})\s*$",
    re.IGNORECASE,
)


def _format_asset_value(amount: float, code: str) -> str:
    """Форматирует результат для фиата и крипты."""
    code = code.upper()
    if code in FIAT_CURRENCIES:
        return format_money(amount, code)
    if amount >= 1:
        return f"{amount:,.4f} {code}"
    return f"{amount:.6f} {code}"


async def open_converter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открывает инструкцию и быстрые кнопки конвертера."""
    if not update.message:
        return

    context.user_data["in_converter"] = True
    all_codes = ", ".join(list(FIAT_CURRENCIES.keys()) + list(SUPPORTED_ASSETS.keys()))

    text = (
        "💱 <b>Умный конвертер валют и крипты</b>\n\n"
        "Просто напиши запрос сообщением в любом формате:\n"
        "• <code>1000 usd to ils</code>\n"
        "• <code>0.25 btc eur</code>\n"
        "• <code>500 ils в ton</code>\n\n"
        f"<b>Доступные коды:</b> <code>{all_codes}</code>\n"
        "Или нажми готовый пример ниже 👇"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_converter_keyboard(),
    )


async def handle_converter_preset(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Обрабатывает нажатие на быстрый пресет конвертации."""
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()
    parts = query.data.split("_")
    # Формат: conv_preset_1000_USD_ILS
    if len(parts) != 5:
        return

    amount = float(parts[2])
    src = parts[3].upper()
    dst = parts[4].upper()

    try:
        result = await market_service.convert_amount(amount, src, dst)
        text = (
            "💱 <b>Результат конвертации</b>\n\n"
            f"<b>{_format_asset_value(amount, src)}</b>  =  "
            f"<b>{_format_asset_value(result, dst)}</b>\n\n"
            "<i>Можешь написать свой запрос текстом, например: 250 usd to ils</i>"
        )
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_converter_keyboard(),
        )
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


async def handle_converter_close(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Закрывает режим подсказки конвертера."""
    query = update.callback_query
    if not query:
        return
    context.user_data.pop("in_converter", None)
    await query.answer()
    await query.edit_message_text("💱 Конвертер закрыт. Выбери раздел в меню 👇")


async def handle_converter_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Ловит текстовый ввод для конвертации, если активен режим конвертера."""
    if not update.message or not update.message.text:
        return
    if not context.user_data.get("in_converter"):
        return

    match = _CONVERTER_PATTERN.match(update.message.text)
    if not match:
        await update.message.reply_text(
            "⚠️ Не понял формат. Напиши, например: <code>100 usd to ils</code> или <code>0.5 btc usd</code>.",
            parse_mode=ParseMode.HTML,
        )
        return

    raw_amount, src, dst = match.groups()
    amount = float(raw_amount.replace(",", "."))
    src = src.upper()
    dst = dst.upper()

    if amount <= 0:
        await update.message.reply_text("⚠️ Сумма должна быть больше нуля.")
        return

    valid_codes = set(FIAT_CURRENCIES.keys()) | set(SUPPORTED_ASSETS.keys())
    if src not in valid_codes or dst not in valid_codes:
        await update.message.reply_text(
            f"⚠️ Поддерживаются только: <code>{', '.join(sorted(valid_codes))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    try:
        result = await market_service.convert_amount(amount, src, dst)
        await update.message.reply_text(
            f"💱 <b>{_format_asset_value(amount, src)}</b>  =  "
            f"<b>{_format_asset_value(result, dst)}</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        await update.message.reply_text(f"⚠️ Ошибка расчёта: {exc}")