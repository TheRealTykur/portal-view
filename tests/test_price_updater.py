from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from app.services.price_updater import (
    _latest_daily_close,
    is_regular_market_session,
)


NY = ZoneInfo("America/New_York")


def test_market_session_boundaries():
    assert not is_regular_market_session(datetime(2026, 12, 21, 9, 29, tzinfo=NY))
    assert is_regular_market_session(datetime(2026, 12, 21, 9, 30, tzinfo=NY))
    assert is_regular_market_session(datetime(2026, 12, 21, 15, 59, tzinfo=NY))
    assert not is_regular_market_session(datetime(2026, 12, 21, 16, 0, tzinfo=NY))
    assert not is_regular_market_session(datetime(2026, 12, 20, 12, 0, tzinfo=NY))


def test_latest_daily_close_returns_price_and_trading_date():
    index = pd.DatetimeIndex(["2026-12-18", "2026-12-21"])
    data = pd.DataFrame({"Close": [250.25, 251.75]}, index=index)

    assert _latest_daily_close(data, "VTI") == (251.75, datetime(2026, 12, 21).date())


def test_latest_daily_close_handles_multiindex_columns():
    columns = pd.MultiIndex.from_tuples([("VTI", "Close"), ("VTI", "Open")])
    data = pd.DataFrame([[250.25, 249.0]], columns=columns,
                        index=pd.DatetimeIndex(["2026-12-21"]))

    assert _latest_daily_close(data, "VTI") == (250.25, datetime(2026, 12, 21).date())
