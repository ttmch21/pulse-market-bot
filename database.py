import aiosqlite
from config import DB_PATH, DEFAULT_CURRENCY


async def init_db(db_path: str = DB_PATH) -> None:
    """Создаёт таблицы базы данных при первом запуске."""
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                base_currency TEXT NOT NULL DEFAULT 'USD',
                is_blocked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                user_id INTEGER NOT NULL,
                asset_symbol TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, asset_symbol),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS portfolio_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                asset_symbol TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                avg_buy_price_usd REAL NOT NULL CHECK (avg_buy_price_usd >= 0),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, asset_symbol),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS price_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                asset_symbol TEXT NOT NULL,
                condition TEXT NOT NULL CHECK (condition IN ('above', 'below')),
                target_price REAL NOT NULL CHECK (target_price > 0),
                currency TEXT NOT NULL DEFAULT 'USD',
                is_active INTEGER NOT NULL DEFAULT 1,
                triggered_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )

        await db.commit()


# ==================== ПОЛЬЗОВАТЕЛИ И НАСТРОЙКИ ====================


async def upsert_user(
    user_id: int,
    username: str | None = None,
    first_name: str | None = None,
    db_path: str = DB_PATH,
) -> dict:
    """Создаёт или обновляет профиль пользователя и возвращает его данные."""
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute(
            """
            INSERT INTO users (user_id, username, first_name, base_currency)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                is_blocked = 0
            """,
            (user_id, username, first_name, DEFAULT_CURRENCY),
        )
        await db.commit()

        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else {}


async def get_user_currency(user_id: int, db_path: str = DB_PATH) -> str:
    """Возвращает базовую валюту пользователя (по умолчанию USD)."""
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT base_currency FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else DEFAULT_CURRENCY


async def set_user_currency(
    user_id: int, currency: str, db_path: str = DB_PATH
) -> None:
    """Сохраняет базовую валюту пользователя в БД."""
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute(
            """
            INSERT INTO users (user_id, base_currency)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                base_currency = excluded.base_currency
            """,
            (user_id, currency),
        )
        await db.commit()


async def get_all_active_user_ids(db_path: str = DB_PATH) -> list[int]:
    """Возвращает ID всех пользователей, не заблокировавших бота."""
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT user_id FROM users WHERE is_blocked = 0"
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]


async def mark_user_blocked(
    user_id: int, is_blocked: bool = True, db_path: str = DB_PATH
) -> None:
    """Помечает пользователя как заблокировавшего бота при ошибке рассылки."""
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "UPDATE users SET is_blocked = ? WHERE user_id = ?",
            (1 if is_blocked else 0, user_id),
        )
        await db.commit()


# ==================== WATCHLIST (ИЗБРАННОЕ) ====================


async def get_watchlist(user_id: int, db_path: str = DB_PATH) -> list[str]:
    """Возвращает список тикеров из избранного пользователя."""
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT asset_symbol FROM watchlist WHERE user_id = ? ORDER BY created_at ASC",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]


async def is_in_watchlist(
    user_id: int, asset_symbol: str, db_path: str = DB_PATH
) -> bool:
    """Проверяет, есть ли монета в избранном."""
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT 1 FROM watchlist WHERE user_id = ? AND asset_symbol = ?",
            (user_id, asset_symbol),
        ) as cursor:
            return await cursor.fetchone() is not None


async def toggle_watchlist(
    user_id: int, asset_symbol: str, db_path: str = DB_PATH
) -> bool:
    """Добавляет или убирает монету из избранного. Возвращает True, если добавлена."""
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            "SELECT 1 FROM watchlist WHERE user_id = ? AND asset_symbol = ?",
            (user_id, asset_symbol),
        ) as cursor:
            exists = await cursor.fetchone() is not None

        if exists:
            await db.execute(
                "DELETE FROM watchlist WHERE user_id = ? AND asset_symbol = ?",
                (user_id, asset_symbol),
            )
            await db.commit()
            return False

        await db.execute(
            "INSERT INTO watchlist (user_id, asset_symbol) VALUES (?, ?)",
            (user_id, asset_symbol),
        )
        await db.commit()
        return True


# ==================== ПОРТФЕЛЬ ====================


async def get_portfolio(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    """Возвращает все позиции портфеля пользователя."""
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT id, user_id, asset_symbol, amount, avg_buy_price_usd, updated_at
            FROM portfolio_items
            WHERE user_id = ?
            ORDER BY asset_symbol ASC
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def add_or_update_portfolio_item(
    user_id: int,
    asset_symbol: str,
    add_amount: float,
    buy_price_usd: float,
    db_path: str = DB_PATH,
) -> dict:
    """
    Добавляет актив в портфель.
    Если актив уже есть — пересчитывает среднюю цену покупки (weighted average).
    """
    if add_amount <= 0:
        raise ValueError("Количество актива должно быть больше нуля.")
    if buy_price_usd < 0:
        raise ValueError("Цена покупки не может быть отрицательной.")

    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT amount, avg_buy_price_usd FROM portfolio_items WHERE user_id = ? AND asset_symbol = ?",
            (user_id, asset_symbol),
        ) as cursor:
            existing = await cursor.fetchone()

        if existing:
            old_amount = existing["amount"]
            old_avg = existing["avg_buy_price_usd"]
            new_amount = old_amount + add_amount
            new_avg = ((old_amount * old_avg) + (add_amount * buy_price_usd)) / new_amount
            await db.execute(
                """
                UPDATE portfolio_items
                SET amount = ?, avg_buy_price_usd = ?, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ? AND asset_symbol = ?
                """,
                (new_amount, new_avg, user_id, asset_symbol),
            )
        else:
            new_amount = add_amount
            new_avg = buy_price_usd
            await db.execute(
                """
                INSERT INTO portfolio_items (user_id, asset_symbol, amount, avg_buy_price_usd)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, asset_symbol, new_amount, new_avg),
            )

        await db.commit()
        return {
            "asset_symbol": asset_symbol,
            "amount": new_amount,
            "avg_buy_price_usd": new_avg,
        }


async def delete_portfolio_item(
    user_id: int, asset_symbol: str, db_path: str = DB_PATH
) -> bool:
    """Удаляет актив из портфеля пользователя."""
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            "DELETE FROM portfolio_items WHERE user_id = ? AND asset_symbol = ?",
            (user_id, asset_symbol),
        )
        await db.commit()
        return cursor.rowcount > 0


# ==================== ЦЕНОВЫЕ АЛЕРТЫ ====================


async def create_alert(
    user_id: int,
    asset_symbol: str,
    condition: str,
    target_price: float,
    currency: str,
    db_path: str = DB_PATH,
) -> int:
    """Создаёт ценовой алерт и возвращает его ID."""
    if condition not in ("above", "below"):
        raise ValueError("Условие алерта должно быть 'above' или 'below'.")
    if target_price <= 0:
        raise ValueError("Целевая цена должна быть больше нуля.")

    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        cursor = await db.execute(
            """
            INSERT INTO price_alerts (user_id, asset_symbol, condition, target_price, currency)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, asset_symbol, condition, target_price, currency),
        )
        await db.commit()
        return cursor.lastrowid or 0


async def get_user_alerts(
    user_id: int, active_only: bool = True, db_path: str = DB_PATH
) -> list[dict]:
    """Возвращает алерты конкретного пользователя."""
    query = "SELECT * FROM price_alerts WHERE user_id = ?"
    if active_only:
        query += " AND is_active = 1"
    query += " ORDER BY created_at DESC"

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, (user_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_all_active_alerts(db_path: str = DB_PATH) -> list[dict]:
    """Возвращает все активные алерты для фоновой проверки."""
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT pa.*
            FROM price_alerts pa
            JOIN users u ON u.user_id = pa.user_id
            WHERE pa.is_active = 1 AND u.is_blocked = 0
            """
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def mark_alert_triggered(alert_id: int, db_path: str = DB_PATH) -> bool:
    """Атомарно деактивирует алерт после срабатывания, чтобы не отправить дважды."""
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            UPDATE price_alerts
            SET is_active = 0, triggered_at = CURRENT_TIMESTAMP
            WHERE id = ? AND is_active = 1
            """,
            (alert_id,),
        )
        await db.commit()
        return cursor.rowcount > 0


async def delete_alert(
    alert_id: int, user_id: int, db_path: str = DB_PATH
) -> bool:
    """Удаляет алерт пользователя."""
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            "DELETE FROM price_alerts WHERE id = ? AND user_id = ?",
            (alert_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0


# ==================== СТАТИСТИКА ДЛЯ АДМИНА ====================


async def get_admin_stats(db_path: str = DB_PATH) -> dict:
    """Собирает сводную статистику по базе для админ-панели."""
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c:
            total_users = (await c.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE is_blocked = 0") as c:
            active_users = (await c.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM portfolio_items") as c:
            portfolio_positions = (await c.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM watchlist") as c:
            watchlist_items = (await c.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM price_alerts WHERE is_active = 1"
        ) as c:
            active_alerts = (await c.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM price_alerts WHERE is_active = 0 AND triggered_at IS NOT NULL"
        ) as c:
            triggered_alerts = (await c.fetchone())[0]

        return {
            "total_users": total_users,
            "active_users": active_users,
            "portfolio_positions": portfolio_positions,
            "watchlist_items": watchlist_items,
            "active_alerts": active_alerts,
            "triggered_alerts": triggered_alerts,
        }