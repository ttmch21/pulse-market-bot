from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from config import (
    BTN_ALERTS,
    BTN_CONVERTER,
    BTN_MARKET,
    BTN_PORTFOLIO,
    BTN_SETTINGS,
    BTN_WATCHLIST,
    FIAT_CURRENCIES,
    SUPPORTED_ASSETS,
)


def get_main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Главное меню бота."""
    keyboard = [
        [KeyboardButton(BTN_MARKET), KeyboardButton(BTN_CONVERTER)],
        [KeyboardButton(BTN_WATCHLIST), KeyboardButton(BTN_PORTFOLIO)],
        [KeyboardButton(BTN_ALERTS), KeyboardButton(BTN_SETTINGS)],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def get_currency_keyboard(current_currency: str) -> InlineKeyboardMarkup:
    """Клавиатура выбора базовой валюты отображения."""
    buttons = []
    for code, info in FIAT_CURRENCIES.items():
        prefix = "✅ " if code == current_currency else ""
        buttons.append(
            InlineKeyboardButton(
                text=f"{prefix}{info['symbol']} {code}",
                callback_data=f"set_curr_{code}",
            )
        )
    return InlineKeyboardMarkup([buttons])


def get_market_overview_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура обзора рынка: кнопки всех монет + обновление."""
    symbols = list(SUPPORTED_ASSETS.keys())
    rows: list[list[InlineKeyboardButton]] = []

    for i in range(0, len(symbols), 3):
        row = [
            InlineKeyboardButton(text=f"🪙 {sym}", callback_data=f"mkt_coin_{sym}")
            for sym in symbols[i : i + 3]
        ]
        rows.append(row)

    rows.append(
        [InlineKeyboardButton(text="🔄 Обновить курсы", callback_data="mkt_refresh")]
    )
    return InlineKeyboardMarkup(rows)


def get_coin_detail_keyboard(
    asset_symbol: str, in_watchlist: bool
) -> InlineKeyboardMarkup:
    """Клавиатура карточки конкретной монеты."""
    fav_text = "🌟 Убрать из избранного" if in_watchlist else "⭐ В избранное"
    keyboard = [
        [
            InlineKeyboardButton(
                text="📉 График цены", callback_data=f"mkt_chart_{asset_symbol}_7"
            ),
            InlineKeyboardButton(
                text="🔔 Создать алерт", callback_data=f"al_quick_{asset_symbol}"
            ),
        ],
        [
            InlineKeyboardButton(text=fav_text, callback_data=f"mkt_fav_{asset_symbol}"),
            InlineKeyboardButton(
                text="🔄 Обновить", callback_data=f"mkt_coin_{asset_symbol}"
            ),
        ],
        [InlineKeyboardButton(text="⬅️ Ко всем активам", callback_data="mkt_list")],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_chart_keyboard(asset_symbol: str, active_days: int) -> InlineKeyboardMarkup:
    """Клавиатура под графиком для переключения таймфрейма."""
    periods = [(1, "24ч"), (7, "7д"), (30, "30д")]
    period_row = []
    for days, label in periods:
        text = f"🔹 {label}" if days == active_days else label
        period_row.append(
            InlineKeyboardButton(
                text=text, callback_data=f"mkt_chart_{asset_symbol}_{days}"
            )
        )

    keyboard = [
        period_row,
        [
            InlineKeyboardButton(
                text=f"⬅️ К карточке {asset_symbol}",
                callback_data=f"mkt_coin_{asset_symbol}",
            ),
            InlineKeyboardButton(text="📈 Все активы", callback_data="mkt_list"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_converter_keyboard() -> InlineKeyboardMarkup:
    """Быстрые пресеты для конвертера."""
    keyboard = [
        [
            InlineKeyboardButton(text="1 BTC → USD", callback_data="conv_preset_1_BTC_USD"),
            InlineKeyboardButton(text="1000 USD → ILS", callback_data="conv_preset_1000_USD_ILS"),
        ],
        [
            InlineKeyboardButton(text="100 EUR → ILS", callback_data="conv_preset_100_EUR_ILS"),
            InlineKeyboardButton(text="50 TON → USD", callback_data="conv_preset_50_TON_USD"),
        ],
        [InlineKeyboardButton(text="✖️ Закрыть подсказку", callback_data="conv_close")],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_watchlist_keyboard(symbols: list[str]) -> InlineKeyboardMarkup:
    """Клавиатура раздела Избранное."""
    if not symbols:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton(text="📈 Открыть рынок", callback_data="mkt_list")]]
        )

    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(symbols), 3):
        rows.append(
            [
                InlineKeyboardButton(text=f"🪙 {sym}", callback_data=f"mkt_coin_{sym}")
                for sym in symbols[i : i + 3]
            ]
        )
    rows.append([InlineKeyboardButton(text="🔄 Обновить", callback_data="wl_refresh")])
    return InlineKeyboardMarkup(rows)


def get_portfolio_keyboard(has_items: bool) -> InlineKeyboardMarkup:
    """Клавиатура обзора портфеля."""
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="➕ Добавить / докупить актив", callback_data="pf_add_start")]
    ]
    if has_items:
        rows.append(
            [
                InlineKeyboardButton(text="🗑 Удалить актив", callback_data="pf_del_menu"),
                InlineKeyboardButton(text="🔄 Обновить P&L", callback_data="pf_refresh"),
            ]
        )
    return InlineKeyboardMarkup(rows)


def get_portfolio_assets_keyboard() -> InlineKeyboardMarkup:
    """Выбор монеты при добавлении в портфель."""
    symbols = list(SUPPORTED_ASSETS.keys())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(symbols), 3):
        rows.append(
            [
                InlineKeyboardButton(text=f"🪙 {sym}", callback_data=f"pf_asset_{sym}")
                for sym in symbols[i : i + 3]
            ]
        )
    rows.append([InlineKeyboardButton(text="✖️ Отмена", callback_data="pf_cancel")])
    return InlineKeyboardMarkup(rows)


def get_portfolio_price_keyboard(market_price_usd: float) -> InlineKeyboardMarkup:
    """Клавиатура на шаге ввода цены покупки (с кнопкой текущей цены)."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=f"⚡ По текущей (${market_price_usd:,.2f})",
                    callback_data="pf_price_market",
                )
            ],
            [InlineKeyboardButton(text="✖️ Отмена", callback_data="pf_cancel")],
        ]
    )


def get_portfolio_cancel_keyboard() -> InlineKeyboardMarkup:
    """Кнопка отмены диалога добавления в портфель."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text="✖️ Отмена", callback_data="pf_cancel")]]
    )


def get_portfolio_delete_keyboard(symbols: list[str]) -> InlineKeyboardMarkup:
    """Клавиатура выбора позиции для удаления из портфеля."""
    rows = [
        [InlineKeyboardButton(text=f"🗑 Удалить {sym}", callback_data=f"pf_del_{sym}")]
        for sym in symbols
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад к портфелю", callback_data="pf_refresh")])
    return InlineKeyboardMarkup(rows)


def get_alerts_keyboard(has_alerts: bool) -> InlineKeyboardMarkup:
    """Клавиатура раздела Алерты."""
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="➕ Создать алерт", callback_data="al_add_start")]
    ]
    if has_alerts:
        rows.append(
            [
                InlineKeyboardButton(text="🗑 Удалить алерт", callback_data="al_del_menu"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="al_refresh"),
            ]
        )
    return InlineKeyboardMarkup(rows)


def get_alert_assets_keyboard() -> InlineKeyboardMarkup:
    """Выбор монеты для создания алерта."""
    symbols = list(SUPPORTED_ASSETS.keys())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(symbols), 3):
        rows.append(
            [
                InlineKeyboardButton(text=f"🪙 {sym}", callback_data=f"al_asset_{sym}")
                for sym in symbols[i : i + 3]
            ]
        )
    rows.append([InlineKeyboardButton(text="✖️ Отмена", callback_data="al_cancel")])
    return InlineKeyboardMarkup(rows)


def get_alert_condition_keyboard() -> InlineKeyboardMarkup:
    """Выбор направления срабатывания алерта."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text="📈 Выше или равно (≥)", callback_data="al_cond_above"),
                InlineKeyboardButton(text="📉 Ниже или равно (≤)", callback_data="al_cond_below"),
            ],
            [InlineKeyboardButton(text="✖️ Отмена", callback_data="al_cancel")],
        ]
    )


def get_alert_cancel_keyboard() -> InlineKeyboardMarkup:
    """Кнопка отмены создания алерта."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text="✖️ Отмена", callback_data="al_cancel")]]
    )


def get_alert_delete_keyboard(alerts: list[dict]) -> InlineKeyboardMarkup:
    """Список кнопок для удаления активных алертов."""
    from utils import format_money

    rows = []
    for al in alerts:
        sign = "≥" if al["condition"] == "above" else "≤"
        price_txt = format_money(float(al["target_price"]), al["currency"])
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🗑 #{al['id']} {al['asset_symbol']} {sign} {price_txt}",
                    callback_data=f"al_del_{al['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад к алертам", callback_data="al_refresh")])
    return InlineKeyboardMarkup(rows)


def get_admin_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура панели администратора."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text="🔄 Обновить сводку", callback_data="adm_refresh"),
                InlineKeyboardButton(text="🌐 Сбросить кэш API", callback_data="adm_flush_cache"),
            ],
            [
                InlineKeyboardButton(text="📢 Рассылка пользователям", callback_data="adm_broadcast_start"),
            ],
        ]
    )


def get_admin_cancel_keyboard() -> InlineKeyboardMarkup:
    """Отмена рассылки."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text="✖️ Отмена", callback_data="adm_cancel")]]
    )


def get_admin_broadcast_confirm_keyboard(recipients_count: int) -> InlineKeyboardMarkup:
    """Подтверждение запуска массовой рассылки."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=f"✅ Отправить ({recipients_count} чел.)",
                    callback_data="adm_broadcast_send",
                )
            ],
            [InlineKeyboardButton(text="✖️ Отмена", callback_data="adm_cancel")],
        ]
    )