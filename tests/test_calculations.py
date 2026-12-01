import pytest

from utils import (
    calculate_portfolio_summary,
    format_compact_money,
    format_money,
    is_alert_triggered,
)


def test_is_alert_triggered_above():
    assert is_alert_triggered("above", 100.0, 100.0) is True
    assert is_alert_triggered("above", 105.5, 100.0) is True
    assert is_alert_triggered("above", 99.9, 100.0) is False


def test_is_alert_triggered_below():
    assert is_alert_triggered("below", 50.0, 50.0) is True
    assert is_alert_triggered("below", 45.0, 50.0) is True
    assert is_alert_triggered("below", 50.1, 50.0) is False


def test_is_alert_triggered_unknown_condition():
    assert is_alert_triggered("invalid", 100.0, 100.0) is False


def test_portfolio_summary_profit_and_fx_conversion():
    items = [
        {"asset_symbol": "BTC", "amount": 0.5, "avg_buy_price_usd": 60000.0},
    ]
    market_data = {
        "BTC": {"prices": {"USD": 80000.0, "ILS": 292000.0}},
    }
    fx_rates = {"USD": 1.0, "ILS": 3.65}

    # Проверка в USD: вложено $30,000, сейчас $40,000 -> +$10,000 (+33.33%)
    usd_res = calculate_portfolio_summary(items, market_data, fx_rates, "USD")
    assert usd_res["total_invested"] == pytest.approx(30000.0)
    assert usd_res["total_current"] == pytest.approx(40000.0)
    assert usd_res["total_pnl"] == pytest.approx(10000.0)
    assert usd_res["total_pnl_pct"] == pytest.approx(33.3333, rel=1e-3)

    # Проверка в ILS: вложено 30,000 * 3.65 = 109,500 ILS, сейчас 146,000 ILS
    ils_res = calculate_portfolio_summary(items, market_data, fx_rates, "ILS")
    assert ils_res["total_invested"] == pytest.approx(109500.0)
    assert ils_res["total_current"] == pytest.approx(146000.0)
    assert ils_res["total_pnl"] == pytest.approx(36500.0)


def test_portfolio_summary_zero_cost_basis():
    items = [{"asset_symbol": "TON", "amount": 100.0, "avg_buy_price_usd": 0.0}]
    market_data = {"TON": {"prices": {"USD": 5.0}}}
    res = calculate_portfolio_summary(items, market_data, {"USD": 1.0}, "USD")
    assert res["total_current"] == pytest.approx(500.0)
    assert res["total_pnl_pct"] == 0.0


def test_formatting_helpers():
    assert format_money(1234.5, "USD") == "$1,234.50"
    assert format_money(0.4521, "ILS") == "₪0.4521"
    assert format_compact_money(1_500_000_000, "USD") == "$1.50B"