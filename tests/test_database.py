import pytest

from database import (
    add_or_update_portfolio_item,
    create_alert,
    delete_portfolio_item,
    get_admin_stats,
    get_all_active_alerts,
    get_portfolio,
    get_user_currency,
    get_watchlist,
    init_db,
    mark_alert_triggered,
    set_user_currency,
    toggle_watchlist,
    upsert_user,
)


@pytest.mark.asyncio
async def test_user_and_currency_persistence(tmp_path):
    db_file = str(tmp_path / "test_pulse.db")
    await init_db(db_file)

    user = await upsert_user(101, "tester", "Alex", db_path=db_file)
    assert user["user_id"] == 101
    assert await get_user_currency(101, db_path=db_file) == "USD"

    await set_user_currency(101, "ILS", db_path=db_file)
    assert await get_user_currency(101, db_path=db_file) == "ILS"


@pytest.mark.asyncio
async def test_watchlist_toggle(tmp_path):
    db_file = str(tmp_path / "test_pulse.db")
    await init_db(db_file)
    await upsert_user(102, "user2", "Dana", db_path=db_file)

    added = await toggle_watchlist(102, "BTC", db_path=db_file)
    assert added is True
    assert await get_watchlist(102, db_path=db_file) == ["BTC"]

    removed = await toggle_watchlist(102, "BTC", db_path=db_file)
    assert removed is False
    assert await get_watchlist(102, db_path=db_file) == []


@pytest.mark.asyncio
async def test_portfolio_weighted_average_and_delete(tmp_path):
    db_file = str(tmp_path / "test_pulse.db")
    await init_db(db_file)
    await upsert_user(103, "investor", "Max", db_path=db_file)

    await add_or_update_portfolio_item(103, "BTC", 0.5, 60000.0, db_path=db_file)
    updated = await add_or_update_portfolio_item(
        103, "BTC", 0.5, 80000.0, db_path=db_file
    )

    assert updated["amount"] == pytest.approx(1.0)
    assert updated["avg_buy_price_usd"] == pytest.approx(70000.0)

    items = await get_portfolio(103, db_path=db_file)
    assert len(items) == 1

    assert await delete_portfolio_item(103, "BTC", db_path=db_file) is True
    assert await get_portfolio(103, db_path=db_file) == []


@pytest.mark.asyncio
async def test_alerts_atomic_trigger_and_stats(tmp_path):
    db_file = str(tmp_path / "test_pulse.db")
    await init_db(db_file)
    await upsert_user(104, "trader", "Leo", db_path=db_file)

    alert_id = await create_alert(
        104, "TON", "above", 10.0, "USD", db_path=db_file
    )
    active = await get_all_active_alerts(db_path=db_file)
    assert len(active) == 1
    assert active[0]["id"] == alert_id

    # Первый вызов атомарно отключает алерт, повторный возвращает False
    assert await mark_alert_triggered(alert_id, db_path=db_file) is True
    assert await mark_alert_triggered(alert_id, db_path=db_file) is False
    assert await get_all_active_alerts(db_path=db_file) == []

    stats = await get_admin_stats(db_path=db_file)
    assert stats["total_users"] == 1
    assert stats["triggered_alerts"] == 1