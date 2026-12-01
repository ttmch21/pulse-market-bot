import logging
from telegram.constants import ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import ContextTypes

from config import SUPPORTED_ASSETS
from database import (
    get_all_active_alerts,
    mark_alert_triggered,
    mark_user_blocked,
)
from services.market_api import market_service
from utils import format_money, is_alert_triggered

logger = logging.getLogger(__name__)


async def check_price_alerts_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Фоновая задача (JobQueue): проверяет активные ценовые алерты
    и отправляет уведомления при достижении целевой цены.
    """
    alerts = await get_all_active_alerts()
    if not alerts:
        return

    try:
        market_data = await market_service.get_market_data()
    except Exception as exc:
        logger.warning("Фоновая проверка алертов пропущена (ошибка API): %s", exc)
        return

    for alert in alerts:
        symbol = alert["asset_symbol"]
        currency = alert["currency"]
        condition = alert["condition"]
        target_price = float(alert["target_price"])

        coin = market_data.get(symbol)
        if not coin:
            continue

        current_price = coin["prices"].get(currency)
        if current_price is None or current_price <= 0:
            continue

        if not is_alert_triggered(condition, float(current_price), target_price):
            continue

        # Атомарно помечаем алерт сработавшим до отправки сообщения
        marked = await mark_alert_triggered(alert["id"])
        if not marked:
            continue

        cond_text = "📈 Выше или равно" if condition == "above" else "📉 Ниже или равно"
        coin_name = SUPPORTED_ASSETS.get(symbol, {}).get("name", symbol)

        message_text = (
            f"🔔 <b>Сработал ценовой алерт!</b>\n\n"
            f"🪙 <b>{coin_name} ({symbol})</b> достиг цели:\n"
            f"• Условие: {cond_text} <b>{format_money(target_price, currency)}</b>\n"
            f"• Текущая цена: <b>{format_money(float(current_price), currency)}</b>\n\n"
            f"<i>Алерт автоматически отключён. Новые алерты — в разделе «🔔 Алерты».</i>"
        )

        try:
            await context.bot.send_message(
                chat_id=alert["user_id"],
                text=message_text,
                parse_mode=ParseMode.HTML,
            )
            logger.info(
                "Отправлено уведомление по алерту #%s пользователю %s (%s)",
                alert["id"],
                alert["user_id"],
                symbol,
            )
        except Forbidden:
            await mark_user_blocked(alert["user_id"], True)
            logger.info("Пользователь %s заблокировал бота.", alert["user_id"])
        except TelegramError as exc:
            logger.warning(
                "Не удалось отправить алерт #%s пользователю %s: %s",
                alert["id"],
                alert["user_id"],
                exc,
            )