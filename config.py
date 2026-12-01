import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError(
        "CRITICAL: TELEGRAM_BOT_TOKEN не задан! Проверь файл .env в корне проекта."
    )

_raw_admin_id = os.getenv("ADMIN_ID", "").strip()
ADMIN_ID: int = int(_raw_admin_id) if _raw_admin_id.isdigit() else 0

DB_PATH: str = "pulse.db"

# Настройки API и фоновых задач
CACHE_TTL_SECONDS: int = 60
ALERT_CHECK_INTERVAL_SECONDS: int = 60

# Поддерживаемые базовые валюты отображения
FIAT_CURRENCIES: dict[str, dict[str, str]] = {
    "USD": {"symbol": "$", "name": "Доллар США"},
    "ILS": {"symbol": "₪", "name": "Израильский шекель"},
    "EUR": {"symbol": "€", "name": "Евро"},
}
DEFAULT_CURRENCY: str = "USD"

# Поддерживаемые криптоактивы (тикер -> данные для CoinGecko API)
SUPPORTED_ASSETS: dict[str, dict[str, str]] = {
    "BTC": {"coingecko_id": "bitcoin", "name": "Bitcoin"},
    "ETH": {"coingecko_id": "ethereum", "name": "Ethereum"},
    "SOL": {"coingecko_id": "solana", "name": "Solana"},
    "TON": {"coingecko_id": "the-open-network", "name": "Toncoin"},
    "BNB": {"coingecko_id": "binancecoin", "name": "BNB"},
    "XRP": {"coingecko_id": "ripple", "name": "XRP"},
}

# Кнопки главного меню
BTN_MARKET = "📈 Рынок и курсы"
BTN_CONVERTER = "💱 Конвертер"
BTN_WATCHLIST = "⭐ Избранное"
BTN_PORTFOLIO = "💼 Портфель"
BTN_ALERTS = "🔔 Алерты"
BTN_SETTINGS = "⚙️ Валюта"