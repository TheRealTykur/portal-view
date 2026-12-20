"""Refresh distinct portfolio ticker prices from Yahoo Finance.

Run as a separate container/process:
    python -m app.services.price_updater
"""

import logging
import time
from datetime import datetime, time as clock_time
from zoneinfo import ZoneInfo

import yfinance as yf

from app import create_app
from app.core.database import get_pool


LOG = logging.getLogger("market_price_updater")
NEW_YORK = ZoneInfo("America/New_York")
POLL_INTERVAL_SECONDS = 15 * 60
CLOSED_MARKET_CHECK_SECONDS = 60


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

UPSERT_PRICE_SQL = """
    INSERT INTO market_prices (symbol, current_price, currency_code, price_updated_at)
    VALUES (%s, %s, %s, NOW())
    ON CONFLICT (symbol) DO UPDATE SET
        current_price = EXCLUDED.current_price,
        currency_code = EXCLUDED.currency_code,
        price_updated_at = NOW();
"""


def is_regular_market_session(now=None):
    """Return whether the current time is within weekday US equity hours.

    This intentionally uses a simple weekday/time window. Yahoo may return
    no new candle on exchange holidays, in which case existing prices remain.
    """
    now = now or datetime.now(NEW_YORK)
    local_time = now.astimezone(NEW_YORK)
    return (
        local_time.weekday() < 5
        and clock_time(9, 30) <= local_time.time().replace(tzinfo=None) < clock_time(16, 0)
    )


def _latest_close(data, symbol):
    """Extract the latest non-null Close from yfinance's flat/MultiIndex output."""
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
    # pandas can return a one-element Series for an unusual column shape.
    if hasattr(value, "iloc"):
        value = value.iloc[0]
    return float(value)


def ensure_market_price_rows(connection):
    """Create placeholder rows for tickers found in transactions."""
    connection.execute(INSERT_MISSING_SYMBOLS_SQL)
    rows = connection.execute(GET_SYMBOLS_SQL).fetchall()
    return [row[0] for row in rows]


def refresh_market_prices():
    """Ensure all portfolio tickers exist and refresh their prices if market is open."""
    with get_pool().connection() as connection:
        symbols = ensure_market_price_rows(connection)

    if not symbols:
        LOG.info("No transaction tickers found; nothing to update.")
        return

    if not is_regular_market_session():
        LOG.info("Market is closed; ensured %d ticker rows exist.", len(symbols))
        return

    LOG.info("Requesting prices for %d unique tickers: %s", len(symbols), ", ".join(symbols))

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
        LOG.exception("Yahoo Finance price download failed; keeping existing prices.")
        return

    updates = []
    for symbol in symbols:
        price = _latest_close(data, symbol)
        if price is None or price < 0:
            LOG.warning("No usable price returned for %s; keeping its previous value.", symbol)
            continue
        updates.append((symbol, price, "USD"))

    if not updates:
        LOG.warning("Yahoo Finance returned no usable prices.")
        return

    with get_pool().connection() as connection:
        for update in updates:
            connection.execute(UPSERT_PRICE_SQL, update)

    LOG.info("Updated %d of %d ticker prices.", len(updates), len(symbols))


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app()
    LOG.info("Market price updater started; polling every 15 minutes during market hours.")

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
