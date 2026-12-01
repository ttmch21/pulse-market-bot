import html
from config import FIAT_CURRENCIES, DEFAULT_CURRENCY


def escape_html(text: str) -> str:
    """Экранирует спецсимволы для безопасной отправки в ParseMode.HTML."""
    return html.escape(str(text))


def get_currency_symbol(currency: str) -> str:
    """Возвращает символ валюты ($, ₪, €)."""
    info = FIAT_CURRENCIES.get(currency.upper())
    if info:
        return info["symbol"]
    return FIAT_CURRENCIES[DEFAULT_CURRENCY]["symbol"]


def format_money(amount: float, currency: str = DEFAULT_CURRENCY) -> str:
    """Форматирует цену с нужной точностью в зависимости от величины."""
    symbol = get_currency_symbol(currency)
    abs_val = abs(amount)

    if abs_val >= 1:
        formatted = f"{amount:,.2f}"
    elif abs_val >= 0.01:
        formatted = f"{amount:.4f}"
    else:
        formatted = f"{amount:.6f}"

    return f"{symbol}{formatted}"


def format_signed_money(amount: float, currency: str = DEFAULT_CURRENCY) -> str:
    """Форматирует денежный P&L со знаком + или -."""
    sign = "+" if amount > 0 else ("-" if amount < 0 else "")
    return f"{sign}{format_money(abs(amount), currency)}"


def format_compact_money(amount: float | None, currency: str = DEFAULT_CURRENCY) -> str:
    """Форматирует крупные суммы сокращённо: $1.85T, $42.30B, $510.2M."""
    if amount is None or amount <= 0:
        return "—"

    symbol = get_currency_symbol(currency)
    if amount >= 1_000_000_000_000:
        return f"{symbol}{amount / 1_000_000_000_000:.2f}T"
    if amount >= 1_000_000_000:
        return f"{symbol}{amount / 1_000_000_000:.2f}B"
    if amount >= 1_000_000:
        return f"{symbol}{amount / 1_000_000:.2f}M"
    return f"{symbol}{amount:,.0f}"


def format_change_pct(change: float | None) -> str:
    """Форматирует изменение цены за 24ч со стрелкой."""
    if change is None:
        return "—"
    if change > 0:
        return f"🟢 +{change:.2f}%"
    if change < 0:
        return f"🔴 {change:.2f}%"
    return "⚪ 0.00%"


def is_alert_triggered(
    condition: str, current_price: float, target_price: float
) -> bool:
    """Проверяет, сработало ли условие ценового алерта."""
    if condition == "above":
        return current_price >= target_price
    if condition == "below":
        return current_price <= target_price
    return False


def calculate_portfolio_summary(
    items: list[dict],
    market_data: dict[str, dict],
    fx_rates: dict[str, float],
    currency: str = DEFAULT_CURRENCY,
) -> dict:
    """
    Рассчитывает стоимость каждой позиции и общий P&L портфеля в выбранной валюте.
    Цена покупки в БД хранится в USD и пересчитывается по текущему курсу fx_rates.
    """
    curr = currency.upper()
    fx_rate = float(fx_rates.get(curr, 1.0))

    positions: list[dict] = []
    total_current = 0.0
    total_invested = 0.0

    for item in items:
        symbol = item["asset_symbol"]
        amount = float(item["amount"])
        avg_buy_usd = float(item["avg_buy_price_usd"])

        coin = market_data.get(symbol, {})
        current_price = float(coin.get("prices", {}).get(curr, 0.0))

        avg_buy_curr = avg_buy_usd * fx_rate
        current_value = amount * current_price
        invested_value = amount * avg_buy_curr
        pnl_value = current_value - invested_value
        pnl_pct = (pnl_value / invested_value * 100.0) if invested_value > 0 else 0.0

        total_current += current_value
        total_invested += invested_value

        positions.append(
            {
                "symbol": symbol,
                "amount": amount,
                "avg_buy_price": avg_buy_curr,
                "current_price": current_price,
                "current_value": current_value,
                "invested_value": invested_value,
                "pnl_value": pnl_value,
                "pnl_pct": pnl_pct,
            }
        )

    total_pnl = total_current - total_invested
    total_pnl_pct = (total_pnl / total_invested * 100.0) if total_invested > 0 else 0.0

    return {
        "currency": curr,
        "positions": positions,
        "total_current": total_current,
        "total_invested": total_invested,
        "total_pnl": total_pnl,
        "total_pnl_pct": total_pnl_pct,
    }