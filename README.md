# ⚡ PULSE — Crypto & FX Intelligence Telegram Bot

An asynchronous FinTech Telegram bot for real-time cryptocurrency & fiat currency tracking, dark-mode price chart generation, multi-currency portfolio P&L analytics, and automated background price alerts.

Built with **Python 3.11+**, **python-telegram-bot (v21+)**, **httpx**, **Matplotlib**, **aiosqlite**, and covered by **pytest** unit tests.

---

## Key Features

### User Features
- **Live Market Data & FX Rates:** Real-time cryptocurrency prices (`BTC`, `ETH`, `SOL`, `TON`, `BNB`, `XRP`) via CoinGecko API and fiat exchange rates (`USD`, `ILS`, `EUR`) via Frankfurter API.
- **In-Memory TTL Caching:** 60-second market cache & 10-minute FX cache with `asyncio.Lock` singleflight protection and graceful stale-cache fallback on network errors.
- **Dark-Mode Price Charts:** Dynamic PNG charts generated in memory (`io.BytesIO`) using Matplotlib inside `asyncio.to_thread` with interactive `24H / 7D / 30D` switching via `edit_message_media`.
- **Smart Converter:** Instant conversion between any supported crypto and fiat currencies via preset buttons or free-text queries (e.g. `1000 usd to ils`, `0.25 btc eur`).
- **Watchlist:** One-tap bookmarking from asset cards for quick price monitoring.
- **Portfolio & P&L Tracker:** Tracks holdings with automatic weighted-average buy price recalculation on additional purchases and live Profit/Loss (`$`, `₪`, `€`, and `%`).
- **Automated Price Alerts:** Background `JobQueue` worker checks active price targets (`≥` / `≤`) every 60 seconds, pushes instant notifications, and atomically disables triggered alerts.

### Admin Features (`/admin`)
- **System & Audience Analytics:** Total/active users, watchlist items, portfolio positions, active & triggered alerts.
- **API & Cache Health Monitor:** Tracks external API calls vs. cache hits, cache freshness, and last API error, with a manual cache flush button.
- **Safe Broadcast Engine:** Message preview, recipient count confirmation, Telegram rate-limit handling (`RetryAfter`), automatic blocked-user flagging (`Forbidden`), and delivery report.

---

## Screenshots

### Live Market Overview
![Market Overview](screenshots/market.png)

### Dynamic Dark-Mode Price Chart
![Price Chart](screenshots/chart.png)

### Portfolio & P&L Analytics
![Portfolio P&L](screenshots/portfolio.png)

### Admin Dashboard & API Health
![Admin Panel](screenshots/admin.png)

---

## Project Structure

```text
pulse-market-bot/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── bot.py                  # Entry point, handler routing & JobQueue setup
├── config.py               # Environment config, supported assets & currencies
├── database.py             # Async SQLite layer (users, watchlist, portfolio, alerts)
├── keyboards.py            # Reply & Inline keyboards
├── utils.py                # Formatting, alert evaluation & P&L calculations
├── services/
│   ├── __init__.py
│   ├── market_api.py       # Async httpx client (CoinGecko + Frankfurter) & TTL cache
│   ├── chart_service.py    # Non-blocking Matplotlib PNG renderer (BytesIO)
│   └── alert_worker.py     # Background price alert worker
├── handlers/
│   ├── __init__.py
│   ├── common.py           # /start, /help, base currency settings
│   ├── market.py           # Market overview, asset cards & chart switching
│   ├── converter.py        # Preset & free-text currency converter
│   ├── portfolio.py        # Watchlist & Portfolio P&L ConversationHandler
│   ├── alerts.py           # Price alerts creation & management
│   └── admin.py            # Admin dashboard, API flush & broadcast flow
└── tests/
    ├── test_calculations.py
    └── test_database.py
```

---

## Installation & Setup

### 1. Clone the repository
```bash
git clone https://github.com/ttmch21/pulse-market-bot.git
cd pulse-market-bot
```

### 2. Create and activate a virtual environment
```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment variables
Copy `.env.example` to `.env` and fill in your credentials:
```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
ADMIN_ID=your_telegram_numeric_id
```

### 5. Run the bot
```bash
python bot.py
```

---

## Running Tests

Unit tests cover P&L math, multi-currency conversion, alert trigger conditions, and async SQLite persistence using isolated temporary databases:

```bash
python -m pytest -v
```

---

## Tech Stack
- **Python 3.11+**
- **python-telegram-bot[job-queue]** (`>=21.0`) — async bot framework & background scheduling
- **httpx** — async HTTP client for REST APIs
- **Matplotlib** — in-memory dark-theme chart generation
- **aiosqlite** — async SQLite persistence
- **pytest / pytest-asyncio** — automated unit & database tests
- **python-dotenv** — environment variable management