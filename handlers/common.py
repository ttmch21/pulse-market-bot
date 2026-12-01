from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from config import FIAT_CURRENCIES
from database import get_user_currency, set_user_currency, upsert_user
from keyboards import get_currency_keyboard, get_main_menu_keyboard
from utils import escape_html


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start с сохранением пользователя в БД."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    user = update.effective_user
    db_user = await upsert_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
    )
    current_curr = db_user.get("base_currency", "USD")
    user_name = escape_html(user.first_name or "друг")

    text = (
        f"⚡ <b>PULSE Market Intelligence</b>\n\n"
        f"Привет, <b>{user_name}</b>! Я твой финансовый трекер в реальном времени.\n\n"
        f"Что я умею:\n"
        f"• 📈 Показывать живые курсы крипты и валют\n"
        f"• 📉 Строить тёмные графики за 24ч / 7д / 30д\n"
        f"• 💱 Конвертировать суммы на лету\n"
        f"• 💼 Считать прибыль и убыток (P&amp;L) портфеля\n"
        f"• 🔔 Присылать пуш-уведомления при достижении цены\n\n"
        f"Текущая базовая валюта: <b>{current_curr}</b>\n"
        f"Выбери раздел в меню ниже 👇"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_main_menu_keyboard(),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help."""
    if not update.message:
        return

    context.user_data.pop("in_converter", None)
    text = (
        "ℹ️ <b>Справка по PULSE Bot</b>\n\n"
        "<b>Основные команды:</b>\n"
        "• /start — главное меню\n"
        "• /help — эта справка\n"
        "• /admin — панель администратора (только для владельца)\n\n"
        "<b>Разделы меню:</b>\n"
        "• <b>Рынок и курсы</b> — актуальные цены и графики\n"
        "• <b>Конвертер</b> — быстрый пересчёт крипты и валют\n"
        "• <b>Избранное</b> — быстрый доступ к важным монетам\n"
        "• <b>Портфель</b> — учёт активов и расчёт P&amp;L\n"
        "• <b>Алерты</b> — автоматические уведомления о цене\n"
        "• <b>Валюта</b> — переключение между USD, ILS и EUR"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показывает меню выбора базовой валюты из БД."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    current_curr = await get_user_currency(update.effective_user.id)
    await update.message.reply_text(
        f"⚙️ <b>Настройки отображения</b>\n\n"
        f"Выбери валюту, в которой показывать цены и портфель (сейчас: <b>{current_curr}</b>):",
        parse_mode=ParseMode.HTML,
        reply_markup=get_currency_keyboard(current_curr),
    )


async def handle_currency_switch(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Сохраняет новую валюту в БД при нажатии на кнопку."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()
    new_curr = query.data.replace("set_curr_", "")
    if new_curr not in FIAT_CURRENCIES:
        return

    await set_user_currency(update.effective_user.id, new_curr)
    await query.edit_message_text(
        f"⚙️ <b>Настройки отображения</b>\n\n"
        f"✅ Базовая валюта изменена на <b>{new_curr}</b> ({FIAT_CURRENCIES[new_curr]['symbol']}) и сохранена в базе.",
        parse_mode=ParseMode.HTML,
        reply_markup=get_currency_keyboard(new_curr),
    )


async def stage_placeholder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Временная заглушка для разделов следующих этапов."""
    if not update.message:
        return
    context.user_data.pop("in_converter", None)
    await update.message.reply_text(
        "🚧 Этот раздел подключим на следующих этапах разработки.",
        reply_markup=get_main_menu_keyboard(),
    )