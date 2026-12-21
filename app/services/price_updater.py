"""Refresh portfolio prices from Yahoo Finance.

Intraday prices are refreshed every 15 minutes during regular U.S. equity
market hours. The most recent completed daily close is stored separately
once per trading date after the close data becomes available.

Run as a separate container/process:
    python -m app.services.price_updater
"""

import logging
import math
import time
from datetime import date, datetime, time as clock_time
from zoneinfo import ZoneInfo

import yfinance as yf

from app import create_app
from app.core.database import get_pool


LOG = logging.getLogger("market_price_updater")
NEW_YORK = ZoneInfo("America/New_York")
POLL_INTERVAL_SECONDS = 15 * 60
CLOSED_MARKET_CHECK_SECONDS = 5 * 60
DAILY_CLOSE_AVAILABLE_TIME = clock_time(16, 15)


INSERT_MISSING_SYMBOLS_SQL = """
    INSERT INTO market_prices (symbol, current_price)
    SELECT DISTINCT UPPER(BTRIM(symbol)), 0
    FROM transactions
    WHERE symbol IS NOT NULL AND BTRIM(symbol) <> ''
    ON CONFLICT (symbol) DO NOTHING;
"""

GET_SYMBOLS_SQL = """
    SELECT DISTINCT UPPER(BTRIM(symbol)) AS symbol
    FROM transactions
    WHERE symbol IS NOT NULL AND BTRIM(symbol) <> ''
    ORDER BY symbol;
"""

UPSERT_INTRADAY_PRICE_SQL = """
    INSERT INTO market_prices (symbol, current_price, currency_code, price_updated_at)
    VALUES (%s, %s, %s, NOW())
    ON CONFLICT (symbol) DO UPDATE SET
        current_price = EXCLUDED.current_price,
        currency_code = EXCLUDED.currency_code,
        price_updated_at = NOW();
"""

UPSERT_DAILY_CLOSE_SQL = """
    INSERT INTO market_prices (
        symbol, current_price, currency_code, price_updated_at,
        closing_price, closing_price_date, closing_price_updated_at
    )
    VALUES (%s, %s, %s, NOW(), %s, %s, NOW())
    ON CONFLICT (symbol) DO UPDATE SET
        current_price = EXCLUDED.current_price,
        price_updated_at = NOW(),
        closing_price = EXCLUDED.closing_price,
        closing_price_date = EXCLUDED.closing_price_date,
        closing_price_updated_at = NOW();
"""

GET_LAST_CLOSE_DATES_SQL = """
    SELECT symbol, closing_price_date
    FROM market_prices
    WHERE symbol = ANY(%s);
"""


def _new_york_now(now=None):
    now = now or datetime.now(NEW_YORK)
    if now.tzinfo is None:
        return now.replace(tzinfo=NEW_YORK)
    return now.astimezone(NEW_YORK)


def is_regular_market_session(now=None):
    """Return whether now is within weekday U.S. equity market hours."""
    local_time = _new_york_now(now)
    return (
        local_time.weekday() < 5
        and clock_time(9, 30) <= local_time.time().replace(tzinfo=None) < clock_time(16, 0)
    )


def _latest_close(data, symbol):
    """Extract the latest non-null Close from flat or MultiIndex yfinance data."""
    if data is None or data.empty:
        return None

    close_series = None
    columns = data.columns

    if getattr(columns, "nlevels", 1) == 1:
        if "Close" in columns:
            close_series = data["Close"]
    else:
        for column in columns:
            parts = {str(part).upper() for part in column}
            if "CLOSE" in parts and symbol.upper() in parts:
                close_series = data[column]
                break

    if close_series is None:
        return None

    close_series = close_series.dropna()
    if close_series.empty:
        return None

    value = close_series.iloc[-1]
    if hasattr(value, "iloc"):
        value = value.iloc[0]

    price = float(value)
    return price if math.isfinite(price) else None


def _latest_daily_close(data, symbol):
    """Return (daily close, exchange-local date) from the latest daily candle."""
    if data is None or data.empty:
        return None

    if getattr(data.columns, "nlevels", 1) == 1:
        close_series = data["Close"] if "Close" in data.columns else None
    else:
        close_series = None
        for column in data.columns:
            parts = {str(part).upper() for part in column}
            if "CLOSE" in parts and symbol.upper() in parts:
                close_series = data[column]
                break

    if close_series is None:
        return None

    close_series = close_series.dropna()
    if close_series.empty:
        return None

    index_value = close_series.index[-1]
    if hasattr(index_value, "to_pydatetime"):
        index_value = index_value.to_pydatetime()
    if isinstance(index_value, datetime):
        if index_value.tzinfo is not None:
            market_date = index_value.astimezone(NEW_YORK).date()
        else:
            market_date = index_value.date()
    elif isinstance(index_value, date):
        market_date = index_value
    else:
        return None

    value = close_series.iloc[-1]
    if hasattr(value, "iloc"):
        value = value.iloc[0]
    price = float(value)
    if not math.isfinite(price) or price < 0:
        return None

    return price, market_date


def ensure_market_price_rows(connection):
    """Create placeholder rows for tickers found in transactions."""
    connection.execute(INSERT_MISSING_SYMBOLS_SQL)
    rows = connection.execute(GET_SYMBOLS_SQL).fetchall()
    return [row[0] for row in rows]


def refresh_intraday_prices(symbols):
    """Refresh the latest available 15-minute candle close."""
    if not symbols:
        return

    LOG.info("Requesting 15-minute prices for %d tickers: %s", len(symbols), ", ".join(symbols))
    try:
        data = yf.download(
            tickers=symbols,
            period="1d",
            interval="15m",
            group_by="ticker",
            auto_adjust=False,
            prepost=False,
            progress=False,
            threads=True,
            timeout=25,
        )
    except Exception:
        LOG.exception("Yahoo Finance intraday download failed; keeping existing prices.")
        return

    updates = []
    for symbol in symbols:
        price = _latest_close(data, symbol)
        if price is None or price < 0:
            LOG.warning("No usable intraday price for %s; keeping its previous value.", symbol)
            continue
        updates.append((symbol, price, "USD"))

    if not updates:
        LOG.warning("Yahoo Finance returned no usable intraday prices.")
        return

    with get_pool().connection() as connection:
        for update in updates:
            connection.execute(UPSERT_INTRADAY_PRICE_SQL, update)

    LOG.info("Updated intraday prices for %d of %d tickers.", len(updates), len(symbols))


def refresh_daily_closes(symbols):
    """Store each symbol's latest completed daily close once per market date.

    On weekdays, do not request the daily close until 4:15 p.m. Eastern to give
    Yahoo Finance time to publish the completed daily candle. Outside weekdays
    this also backfills the most recent available daily candle if one is missing.
    """
    if not symbols:
        return

    local_now = _new_york_now()
    if local_now.weekday() < 5 and local_now.time().replace(tzinfo=None) < DAILY_CLOSE_AVAILABLE_TIME:
        return

    with get_pool().connection() as connection:
        last_close_rows = connection.execute(GET_LAST_CLOSE_DATES_SQL, (symbols,)).fetchall()
    last_close_dates = {symbol: close_date for symbol, close_date in last_close_rows}

    try:
        data = yf.download(
            tickers=symbols,
            period="10d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            prepost=False,
            progress=False,
            threads=True,
            timeout=25,
        )
    except Exception:
        LOG.exception("Yahoo Finance daily-close download failed; will retry.")
        return

    updates = []
    for symbol in symbols:
        result = _latest_daily_close(data, symbol)
        if result is None:
            LOG.warning("No usable daily close returned for %s; will retry.", symbol)
            continue

        closing_price, closing_date = result
        previous_date = last_close_dates.get(symbol)
        if previous_date is not None and closing_date <= previous_date:
            continue

        updates.append((symbol, closing_price, "USD", closing_price, closing_date))

    if not updates:
        LOG.info("No new daily closing prices to store.")
        return

    with get_pool().connection() as connection:
        for update in updates:
            connection.execute(UPSERT_DAILY_CLOSE_SQL, update)

    LOG.info("Stored daily closing prices for %d of %d tickers.", len(updates), len(symbols))


def refresh_market_prices():
    """Ensure symbols exist, refresh intraday prices, and capture daily closes."""
    with get_pool().connection() as connection:
        symbols = ensure_market_price_rows(connection)

    if not symbols:
        LOG.info("No transaction tickers found; nothing to update.")
        return

    if is_regular_market_session():
        refresh_intraday_prices(symbols)
    else:
        LOG.info("Market is closed; intraday prices were not refreshed.")

    refresh_daily_closes(symbols)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app()
    LOG.info(
        "Market updater started: 15-minute intraday refreshes during market hours; "
        "daily close capture after 4:15 p.m. Eastern."
    )

    while True:
        try:
            with app.app_context():
                refresh_market_prices()
        except Exception:
            LOG.exception("Price update cycle failed; will retry.")

        delay = (
            POLL_INTERVAL_SECONDS
            if is_regular_market_session()
            else CLOSED_MARKET_CHECK_SECONDS
        )
        time.sleep(delay)


if __name__ == "__main__":
    main()
