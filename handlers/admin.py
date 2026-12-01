import asyncio
import logging
from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import (
    ADMIN_ID,
    BTN_ALERTS,
    BTN_CONVERTER,
    BTN_MARKET,
    BTN_PORTFOLIO,
    BTN_SETTINGS,
    BTN_WATCHLIST,
)
from database import get_admin_stats, get_all_active_user_ids, mark_user_blocked
from keyboards import (
    get_admin_broadcast_confirm_keyboard,
    get_admin_cancel_keyboard,
    get_admin_keyboard,
)
from services.market_api import market_service
from utils import escape_html

logger = logging.getLogger(__name__)

ADM_BROADCAST_TEXT, ADM_BROADCAST_CONFIRM = range(2)

_MENU_TEXTS = [
    BTN_MARKET,
    BTN_CONVERTER,
    BTN_WATCHLIST,
    BTN_PORTFOLIO,
    BTN_ALERTS,
    BTN_SETTINGS,
]


def _is_admin(user_id: int | None) -> bool:
    return ADMIN_ID != 0 and user_id == ADMIN_ID


async def _build_admin_dashboard_text() -> str:
    stats = await get_admin_stats()
    api = market_service.get_api_status()

    crypto_state = "✅ загружен" if api["crypto_cached"] else "⏳ пуст"
    fx_state = "✅ загружен" if api["fx_cached"] else "⏳ пуст"
    err_line = escape_html(api["last_error"]) if api["last_error"] else "Нет ошибок ✅"

    return (
        "🛡 <b>Панель администратора PULSE</b>\n\n"
        "<b>👥 Аудитория и активность:</b>\n"
        f"• Всего пользователей: <b>{stats['total_users']}</b> "
        f"(активных: <b>{stats['active_users']}</b>)\n"
        f"• Монет в избранном: <b>{stats['watchlist_items']}</b>\n"
        f"• Позиций в портфелях: <b>{stats['portfolio_positions']}</b>\n"
        f"• Активных алертов: <b>{stats['active_alerts']}</b> "
        f"(сработало: <b>{stats['triggered_alerts']}</b>)\n\n"
        "<b>🌐 Состояние API и кэша:</b>\n"
        f"• Кэш крипты: {crypto_state} ({api['cache_age']})\n"
        f"• Кэш валют (FX): {fx_state}\n"
        f"• Запросов к внешним API: <b>{api['api_requests']}</b>\n"
        f"• Ответов из кэша (экономия): <b>{api['cache_hits']}</b>\n"
        f"• Последняя ошибка: <code>{err_line}</code>\n"
        f"• Время проверки: <i>{api['checked_at_utc']}</i>"
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Открывает админ-панель по команде /admin."""
    if not update.message or not update.effective_user:
        return

    context.user_data.pop("in_converter", None)
    if not _is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ У вас нет доступа к панели администратора.")
        return

    text = await _build_admin_dashboard_text()
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=get_admin_keyboard(),
    )


async def handle_admin_refresh(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Обновляет сводку админ-панели."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    if not _is_admin(update.effective_user.id):
        await query.answer("⛔ Нет доступа", show_alert=True)
        return

    try:
        text = await _build_admin_dashboard_text()
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_admin_keyboard(),
        )
        await query.answer("✅ Сводка обновлена")
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            await query.answer("Данные не изменились")
        else:
            raise


async def handle_admin_flush_cache(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Принудительно запрашивает свежие курсы у обоих внешних API."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    if not _is_admin(update.effective_user.id):
        await query.answer("⛔ Нет доступа", show_alert=True)
        return

    await query.answer("⏳ Обновляю кэш из API...")
    try:
        await market_service.get_market_data(force_refresh=True)
        await market_service.get_fx_rates(force_refresh=True)
    except Exception as exc:
        logger.warning("Ошибка при сбросе кэша админом: %s", exc)

    text = await _build_admin_dashboard_text()
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_admin_keyboard(),
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


# ==================== РАССЫЛКА (BROADCAST) ====================


async def adm_broadcast_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Шаг 1: запрос текста рассылки."""
    query = update.callback_query
    if not query or not update.effective_user:
        return ConversationHandler.END

    if not _is_admin(update.effective_user.id):
        await query.answer("⛔ Нет доступа", show_alert=True)
        return ConversationHandler.END

    await query.answer()
    await query.edit_message_text(
        "📢 <b>Новая рассылка пользователям</b>\n\n"
        "Напиши текст объявления одним сообщением.\n"
        "Перед отправкой я покажу предпросмотр для подтверждения 👇",
        parse_mode=ParseMode.HTML,
        reply_markup=get_admin_cancel_keyboard(),
    )
    return ADM_BROADCAST_TEXT


async def adm_broadcast_preview(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Шаг 2: предпросмотр текста и запрос подтверждения."""
    if not update.message or not update.message.text or not update.effective_user:
        return ADM_BROADCAST_TEXT

    if not _is_admin(update.effective_user.id):
        return ConversationHandler.END

    msg_text = update.message.text.strip()
    if not msg_text:
        await update.message.reply_text("⚠️ Сообщение не может быть пустым.")
        return ADM_BROADCAST_TEXT

    recipients = await get_all_active_user_ids()
    if not recipients:
        await update.message.reply_text("Нет активных пользователей для рассылки.")
        return ConversationHandler.END

    context.user_data["adm_broadcast_msg"] = msg_text
    await update.message.reply_text(
        f"👀 <b>Предпросмотр рассылки:</b>\n\n"
        f"<blockquote>{escape_html(msg_text)}</blockquote>\n\n"
        f"Получателей: <b>{len(recipients)}</b>. Отправляем?",
        parse_mode=ParseMode.HTML,
        reply_markup=get_admin_broadcast_confirm_keyboard(len(recipients)),
    )
    return ADM_BROADCAST_CONFIRM


async def adm_broadcast_send(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Выполняет рассылку с защитой от лимитов Telegram и отчётом."""
    query = update.callback_query
    if not query or not update.effective_user:
        return ConversationHandler.END

    if not _is_admin(update.effective_user.id):
        await query.answer("⛔ Нет доступа", show_alert=True)
        return ConversationHandler.END

    msg_text = context.user_data.pop("adm_broadcast_msg", None)
    if not msg_text:
        await query.answer("Текст рассылки не найден", show_alert=True)
        return ConversationHandler.END

    recipients = await get_all_active_user_ids()
    await query.answer("🚀 Запускаю рассылку...")
    await query.edit_message_text(f"⏳ Отправка сообщения ({len(recipients)} чел.)...")

    sent = 0
    blocked = 0
    failed = 0

    for uid in recipients:
        try:
            await context.bot.send_message(chat_id=uid, text=msg_text)
            sent += 1
        except RetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 0.5)
            try:
                await context.bot.send_message(chat_id=uid, text=msg_text)
                sent += 1
            except TelegramError:
                failed += 1
        except Forbidden:
            await mark_user_blocked(uid, True)
            blocked += 1
        except TelegramError:
            failed += 1

        await asyncio.sleep(0.05)

    dashboard = await _build_admin_dashboard_text()
    await query.edit_message_text(
        f"📢 <b>Рассылка завершена!</b>\n"
        f"• ✅ Доставлено: <b>{sent}</b>\n"
        f"• 🚫 Заблокировали бота: <b>{blocked}</b>\n"
        f"• ⚠️ Прочие ошибки: <b>{failed}</b>\n\n"
        f"{dashboard}",
        parse_mode=ParseMode.HTML,
        reply_markup=get_admin_keyboard(),
    )
    return ConversationHandler.END


async def adm_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отмена рассылки."""
    context.user_data.pop("adm_broadcast_msg", None)
    if update.callback_query:
        await update.callback_query.answer("Отменено")
        text = await _build_admin_dashboard_text()
        await update.callback_query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=get_admin_keyboard(),
        )
    elif update.message:
        await update.message.reply_text("✖️ Рассылка отменена.")
    return ConversationHandler.END


async def adm_cancel_on_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Закрывает рассылку при нажатии кнопки меню."""
    context.user_data.pop("adm_broadcast_msg", None)
    if update.message:
        await update.message.reply_text(
            "✖️ Рассылка отменена. Нажми нужный раздел меню ещё раз."
        )
    return ConversationHandler.END


def build_admin_broadcast_handler() -> ConversationHandler:
    """Собирает ConversationHandler для рассылки админа."""
    text_filter = filters.TEXT & ~filters.COMMAND & ~filters.Text(_MENU_TEXTS)
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(adm_broadcast_start, pattern=r"^adm_broadcast_start$"),
        ],
        states={
            ADM_BROADCAST_TEXT: [
                MessageHandler(text_filter, adm_broadcast_preview),
            ],
            ADM_BROADCAST_CONFIRM: [
                CallbackQueryHandler(adm_broadcast_send, pattern=r"^adm_broadcast_send$"),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(adm_cancel, pattern=r"^adm_cancel$"),
            CommandHandler("cancel", adm_cancel),
            MessageHandler(filters.Text(_MENU_TEXTS), adm_cancel_on_menu),
        ],
        allow_reentry=True,
    )