import asyncio
import logging
import time
from datetime import datetime, timezone

import httpx

from config import CACHE_TTL_SECONDS, FIAT_CURRENCIES, SUPPORTED_ASSETS

logger = logging.getLogger(__name__)

COINGECKO_BASE_URL = "https://api.coingecko.com/api/v3"
FRANKFURTER_URL = "https://api.frankfurter.app/latest"

_HTTP_HEADERS = {
    "User-Agent": "PULSE-Market-Bot/1.0",
    "Accept": "application/json",
}


class MarketDataService:
    """Асинхронный сервис получения курсов крипты и валют с TTL-кэшем."""

    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS) -> None:
        self.ttl = ttl_seconds
        self._crypto_cache: dict[str, dict] = {}
        self._crypto_updated_at: float = 0.0

        self._fx_cache: dict[str, float] = {}
        self._fx_updated_at: float = 0.0

        # Кэш исторических точек для графиков (ключ: "BTC_USD_7")
        self._history_cache: dict[str, tuple[float, list[tuple[int, float]]]] = {}

        self._lock = asyncio.Lock()

        # Метрики для админ-панели (Этап 7)
        self.api_requests_count: int = 0
        self.cache_hits_count: int = 0
        self.last_error: str | None = None

    def _is_fresh(self, updated_at: float, ttl: int | None = None) -> bool:
        limit = ttl if ttl is not None else self.ttl
        return updated_at > 0 and (time.monotonic() - updated_at) < limit

    async def get_market_data(self, force_refresh: bool = False) -> dict[str, dict]:
        """
        Возвращает словарь с ценами по каждому тикеру из SUPPORTED_ASSETS.
        При ошибке сети безопасно отдаёт последний кэш (если он есть).
        """
        if not force_refresh and self._is_fresh(self._crypto_updated_at):
            self.cache_hits_count += 1
            return self._crypto_cache

        async with self._lock:
            if not force_refresh and self._is_fresh(self._crypto_updated_at):
                self.cache_hits_count += 1
                return self._crypto_cache

            ids_param = ",".join(
                info["coingecko_id"] for info in SUPPORTED_ASSETS.values()
            )
            vs_param = ",".join(code.lower() for code in FIAT_CURRENCIES.keys())

            try:
                self.api_requests_count += 1
                async with httpx.AsyncClient(
                    timeout=10.0, headers=_HTTP_HEADERS
                ) as client:
                    resp = await client.get(
                        f"{COINGECKO_BASE_URL}/simple/price",
                        params={
                            "ids": ids_param,
                            "vs_currencies": vs_param,
                            "include_24hr_change": "true",
                            "include_24hr_vol": "true",
                            "include_market_cap": "true",
                        },
                    )
                    resp.raise_for_status()
                    raw = resp.json()

                parsed: dict[str, dict] = {}
                for symbol, meta in SUPPORTED_ASSETS.items():
                    cg_id = meta["coingecko_id"]
                    coin_data = raw.get(cg_id, {})
                    if not coin_data:
                        continue

                    prices = {
                        code: float(coin_data.get(code.lower(), 0.0))
                        for code in FIAT_CURRENCIES.keys()
                    }
                    changes = {
                        code: coin_data.get(f"{code.lower()}_24h_change")
                        for code in FIAT_CURRENCIES.keys()
                    }
                    volumes = {
                        code: coin_data.get(f"{code.lower()}_24h_vol")
                        for code in FIAT_CURRENCIES.keys()
                    }
                    mcaps = {
                        code: coin_data.get(f"{code.lower()}_market_cap")
                        for code in FIAT_CURRENCIES.keys()
                    }

                    parsed[symbol] = {
                        "symbol": symbol,
                        "name": meta["name"],
                        "coingecko_id": cg_id,
                        "prices": prices,
                        "changes_24h": changes,
                        "volumes_24h": volumes,
                        "market_caps": mcaps,
                    }

                if parsed:
                    self._crypto_cache = parsed
                    self._crypto_updated_at = time.monotonic()
                    self.last_error = None
                    return self._crypto_cache

            except Exception as exc:
                self.last_error = f"CoinGecko: {exc}"
                logger.warning("Ошибка получения курсов CoinGecko: %s", exc)

            if self._crypto_cache:
                return self._crypto_cache
            raise RuntimeError("Не удалось загрузить рыночные данные. Попробуй через минуту.")

    async def get_fx_rates(self, force_refresh: bool = False) -> dict[str, float]:
        """
        Возвращает курсы валют относительно 1 USD: {"USD": 1.0, "ILS": ..., "EUR": ...}.
        """
        # Курсы фиата меняются плавнее, кэшируем на 10 минут
        fx_ttl = 600
        if not force_refresh and self._is_fresh(self._fx_updated_at, ttl=fx_ttl):
            self.cache_hits_count += 1
            return self._fx_cache

        async with self._lock:
            if not force_refresh and self._is_fresh(self._fx_updated_at, ttl=fx_ttl):
                self.cache_hits_count += 1
                return self._fx_cache

            targets = ",".join(code for code in FIAT_CURRENCIES.keys() if code != "USD")
            try:
                self.api_requests_count += 1
                async with httpx.AsyncClient(
                    timeout=10.0, headers=_HTTP_HEADERS
                ) as client:
                    resp = await client.get(
                        FRANKFURTER_URL,
                        params={"from": "USD", "to": targets},
                    )
                    resp.raise_for_status()
                    data = resp.json()

                rates = {"USD": 1.0}
                for code, val in data.get("rates", {}).items():
                    rates[code.upper()] = float(val)

                self._fx_cache = rates
                self._fx_updated_at = time.monotonic()
                return self._fx_cache

            except Exception as exc:
                self.last_error = f"FX API: {exc}"
                logger.warning("Ошибка Frankfurter FX API: %s", exc)

            # Резервный расчёт кросс-курса через BTC, если FX API временно недоступен
            if self._fx_cache:
                return self._fx_cache

            crypto = await self.get_market_data()
            btc = crypto.get("BTC", {}).get("prices", {})
            btc_usd = btc.get("USD", 0)
            if btc_usd > 0:
                fallback = {"USD": 1.0}
                for code in FIAT_CURRENCIES.keys():
                    if code != "USD" and btc.get(code, 0) > 0:
                        fallback[code] = round(btc[code] / btc_usd, 4)
                return fallback

            return {"USD": 1.0, "ILS": 3.65, "EUR": 0.92}

    async def get_price_history(
        self, asset_symbol: str, currency: str = "USD", days: int = 1
    ) -> list[tuple[int, float]]:
        """
        Загружает исторические точки [(timestamp_ms, price), ...] для графиков (Этап 4).
        """
        symbol = asset_symbol.upper()
        curr = currency.upper()
        if symbol not in SUPPORTED_ASSETS:
            raise ValueError(f"Неизвестный актив: {symbol}")

        cache_key = f"{symbol}_{curr}_{days}"
        cached = self._history_cache.get(cache_key)
        if cached and (time.monotonic() - cached[0]) < 180:
            self.cache_hits_count += 1
            return cached[1]

        cg_id = SUPPORTED_ASSETS[symbol]["coingecko_id"]
        self.api_requests_count += 1
        async with httpx.AsyncClient(timeout=12.0, headers=_HTTP_HEADERS) as client:
            resp = await client.get(
                f"{COINGECKO_BASE_URL}/coins/{cg_id}/market_chart",
                params={"vs_currency": curr.lower(), "days": str(days)},
            )
            resp.raise_for_status()
            data = resp.json()

        points = [(int(item[0]), float(item[1])) for item in data.get("prices", [])]
        if points:
            self._history_cache[cache_key] = (time.monotonic(), points)
        return points

    async def convert_amount(
        self, amount: float, from_code: str, to_code: str
    ) -> float:
        """Конвертирует любую сумму между поддерживаемыми фиатом и криптой."""
        src = from_code.upper()
        dst = to_code.upper()

        if src == dst:
            return amount

        usd_rate_src = await self._get_usd_price(src)
        usd_rate_dst = await self._get_usd_price(dst)

        amount_in_usd = amount * usd_rate_src
        return amount_in_usd / usd_rate_dst

    async def _get_usd_price(self, code: str) -> float:
        """Возвращает стоимость 1 единицы актива (крипты или фиата) в USD."""
        if code in SUPPORTED_ASSETS:
            market = await self.get_market_data()
            return float(market[code]["prices"]["USD"])

        if code in FIAT_CURRENCIES:
            if code == "USD":
                return 1.0
            fx = await self.get_fx_rates()
            rate_per_usd = fx.get(code)
            if not rate_per_usd or rate_per_usd <= 0:
                raise ValueError(f"Не удалось получить курс для {code}")
            return 1.0 / rate_per_usd

        raise ValueError(f"Валюта или монета '{code}' не поддерживается.")

    def get_cache_age_text(self) -> str:
        """Возвращает человекочитаемый возраст кэша."""
        if self._crypto_updated_at <= 0:
            return "ещё не загружен"
        seconds = int(time.monotonic() - self._crypto_updated_at)
        if seconds < 5:
            return "только что"
        return f"{seconds} сек. назад"

    def get_api_status(self) -> dict:
        """Сводка состояния API и кэша для админ-панели."""
        return {
            "crypto_cached": bool(self._crypto_cache),
            "fx_cached": bool(self._fx_cache),
            "cache_age": self.get_cache_age_text(),
            "api_requests": self.api_requests_count,
            "cache_hits": self.cache_hits_count,
            "last_error": self.last_error,
            "checked_at_utc": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
        }


# Единый экземпляр сервиса для всего приложения
market_service = MarketDataService()