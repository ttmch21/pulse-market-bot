import logging
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from config import (
    ALERT_CHECK_INTERVAL_SECONDS,
    BTN_ALERTS,
    BTN_CONVERTER,
    BTN_MARKET,
    BTN_PORTFOLIO,
    BTN_SETTINGS,
    BTN_WATCHLIST,
    TELEGRAM_BOT_TOKEN,
)
from database import init_db
from handlers.admin import (
    admin_command,
    build_admin_broadcast_handler,
    handle_admin_flush_cache,
    handle_admin_refresh,
)
from handlers.alerts import (
    build_alerts_conversation_handler,
    handle_alert_delete_item,
    handle_alerts_delete_menu,
    handle_alerts_refresh,
    open_alerts,
)
from handlers.common import (
    handle_currency_switch,
    help_command,
    settings_menu,
    start_command,
)
from handlers.converter import (
    handle_converter_close,
    handle_converter_preset,
    handle_converter_text,
    open_converter,
)
from handlers.market import (
    handle_coin_chart,
    handle_coin_detail,
    handle_market_list,
    handle_market_refresh,
    handle_toggle_watchlist_from_card,
    open_market,
)
from handlers.portfolio import (
    build_portfolio_conversation_handler,
    handle_portfolio_delete_item,
    handle_portfolio_delete_menu,
    handle_portfolio_refresh,
    handle_watchlist_refresh,
    open_portfolio,
    open_watchlist,
)
from services.alert_worker import check_price_alerts_job

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


async def post_init(application: Application) -> None:
    """Инициализация БД и запуск фонового мониторинга цен."""
    await init_db()
    logger.info("База данных SQLite инициализирована.")

    if application.job_queue:
        application.job_queue.run_repeating(
            check_price_alerts_job,
            interval=ALERT_CHECK_INTERVAL_SECONDS,
            first=15,
            name="price_alerts_worker",
        )
        logger.info(
            "Фоновый воркер алертов запущен (интервал: %s сек).",
            ALERT_CHECK_INTERVAL_SECONDS,
        )


def main() -> None:
    application = (
        ApplicationBuilder()
        .token(TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Базовые команды
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))

    # Админ-панель (Этап 7)
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(build_admin_broadcast_handler())
    application.add_handler(
        CallbackQueryHandler(handle_admin_refresh, pattern=r"^adm_refresh$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_admin_flush_cache, pattern=r"^adm_flush_cache$")
    )

    # Настройки валюты
    application.add_handler(
        MessageHandler(filters.Text([BTN_SETTINGS]), settings_menu)
    )
    application.add_handler(
        CallbackQueryHandler(handle_currency_switch, pattern=r"^set_curr_")
    )

    # Рынок, курсы и графики (Этапы 3–4)
    application.add_handler(
        MessageHandler(filters.Text([BTN_MARKET]), open_market)
    )
    application.add_handler(
        CallbackQueryHandler(handle_market_list, pattern=r"^mkt_list$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_market_refresh, pattern=r"^mkt_refresh$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_coin_chart, pattern=r"^mkt_chart_")
    )
    application.add_handler(
        CallbackQueryHandler(handle_coin_detail, pattern=r"^mkt_coin_")
    )
    application.add_handler(
        CallbackQueryHandler(handle_toggle_watchlist_from_card, pattern=r"^mkt_fav_")
    )

    # Конвертер (Этап 3)
    application.add_handler(
        MessageHandler(filters.Text([BTN_CONVERTER]), open_converter)
    )
    application.add_handler(
        CallbackQueryHandler(handle_converter_preset, pattern=r"^conv_preset_")
    )
    application.add_handler(
        CallbackQueryHandler(handle_converter_close, pattern=r"^conv_close$")
    )

    # Избранное и Портфель (Этап 5)
    application.add_handler(
        MessageHandler(filters.Text([BTN_WATCHLIST]), open_watchlist)
    )
    application.add_handler(
        CallbackQueryHandler(handle_watchlist_refresh, pattern=r"^wl_refresh$")
    )
    application.add_handler(build_portfolio_conversation_handler())
    application.add_handler(
        MessageHandler(filters.Text([BTN_PORTFOLIO]), open_portfolio)
    )
    application.add_handler(
        CallbackQueryHandler(handle_portfolio_refresh, pattern=r"^pf_refresh$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_portfolio_delete_menu, pattern=r"^pf_del_menu$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_portfolio_delete_item, pattern=r"^pf_del_")
    )

    # Ценовые алерты (Этап 6)
    application.add_handler(build_alerts_conversation_handler())
    application.add_handler(
        MessageHandler(filters.Text([BTN_ALERTS]), open_alerts)
    )
    application.add_handler(
        CallbackQueryHandler(handle_alerts_refresh, pattern=r"^al_refresh$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_alerts_delete_menu, pattern=r"^al_del_menu$")
    )
    application.add_handler(
        CallbackQueryHandler(handle_alert_delete_item, pattern=r"^al_del_")
    )

    # Текстовый ввод для конвертера (в конце)
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_converter_text)
    )

    logger.info("PULSE Bot запущен и готов к работе...")
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()