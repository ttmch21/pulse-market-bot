import asyncio
import io
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # Отключаем GUI-окна до импорта остальных модулей

import matplotlib.dates as mdates
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter


def _render_chart_sync(
    symbol: str,
    currency: str,
    days: int,
    points: list[tuple[int, float]],
) -> io.BytesIO:
    """Синхронно строит тёмный PNG-график цены и возвращает его в BytesIO."""
    if len(points) < 2:
        raise ValueError("Недостаточно данных для построения графика.")

    dates = [datetime.fromtimestamp(ts / 1000) for ts, _ in points]
    prices = [price for _, price in points]

    first_price = prices[0]
    last_price = prices[-1]
    min_price = min(prices)
    max_price = max(prices)
    change_pct = ((last_price - first_price) / first_price * 100) if first_price else 0.0

    is_up = last_price >= first_price
    line_color = "#00E676" if is_up else "#FF5252"
    bg_color = "#0D1117"
    panel_color = "#161B22"
    grid_color = "#21262D"
    text_color = "#E6EDF3"
    muted_color = "#8B949E"

    period_label = "24H" if days == 1 else f"{days}D"
    sign = "+" if change_pct >= 0 else ""

    fig = Figure(figsize=(9, 4.8), facecolor=bg_color)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111, facecolor=panel_color)

    # Линия цены и мягкая заливка под ней
    ax.plot(dates, prices, color=line_color, linewidth=2.2, zorder=3)
    ax.fill_between(
        dates,
        prices,
        min_price,
        color=line_color,
        alpha=0.14,
        zorder=2,
    )

    # Точка текущей цены
    ax.scatter([dates[-1]], [last_price], color=line_color, s=45, zorder=4)

    # Заголовок графика
    if last_price >= 1:
        price_str = f"{last_price:,.2f} {currency}"
    else:
        price_str = f"{last_price:.4f} {currency}"

    ax.set_title(
        f"{symbol} / {currency}  •  {period_label}   |   {price_str} ({sign}{change_pct:.2f}%)",
        color=text_color,
        fontsize=13,
        fontweight="bold",
        pad=14,
        loc="left",
    )

    # Сетка и рамки
    ax.grid(True, color=grid_color, linestyle="--", linewidth=0.7, alpha=0.8)
    for spine_name in ("top", "right"):
        ax.spines[spine_name].set_visible(False)
    for spine_name in ("left", "bottom"):
        ax.spines[spine_name].set_color("#30363D")

    ax.tick_params(axis="both", colors=muted_color, labelsize=9)

    # Форматирование оси времени
    if days == 1:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    else:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=8))

    # Форматирование оси цен
    def _y_fmt(val: float, _pos: int) -> str:
        if abs(val) >= 1000:
            return f"{val:,.0f}"
        if abs(val) >= 1:
            return f"{val:,.2f}"
        return f"{val:.4f}"

    ax.yaxis.set_major_formatter(FuncFormatter(_y_fmt))

    # Небольшой отступ сверху/снизу, чтобы линия не прилипала к краям
    price_range = max_price - min_price
    margin = price_range * 0.12 if price_range > 0 else (last_price * 0.02 or 1.0)
    ax.set_ylim(min_price - margin * 0.5, max_price + margin)

    # Подпись Low / High в правом нижнем углу
    low_txt = f"{min_price:,.2f}" if min_price >= 1 else f"{min_price:.4f}"
    high_txt = f"{max_price:,.2f}" if max_price >= 1 else f"{max_price:.4f}"
    ax.text(
        0.99,
        0.03,
        f"Low: {low_txt}   •   High: {high_txt} {currency}",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.5,
        color=muted_color,
    )

    buf = io.BytesIO()
    fig.savefig(
        buf,
        format="png",
        dpi=160,
        bbox_inches="tight",
        pad_inches=0.25,
        facecolor=bg_color,
    )
    buf.seek(0)
    return buf


async def generate_price_chart(
    symbol: str,
    currency: str,
    days: int,
    points: list[tuple[int, float]],
) -> io.BytesIO:
    """Асинхронная обёртка для генерации графика без блокировки бота."""
    return await asyncio.to_thread(
        _render_chart_sync, symbol, currency, days, points
    )