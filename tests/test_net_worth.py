from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.services.net_worth import (
    calculate_current_net_worth,
    is_monthly_snapshot_due,
)

NY = ZoneInfo("America/New_York")


def test_monthly_snapshot_schedule_uses_eastern_time():
    assert not is_monthly_snapshot_due(datetime(2026, 12, 13, 23, 58, 59, tzinfo=NY))
    assert is_monthly_snapshot_due(datetime(2026, 12, 13, 23, 59, 0, tzinfo=NY))
    assert is_monthly_snapshot_due(datetime(2026, 12, 13, 23, 59, 59, tzinfo=NY))
    assert not is_monthly_snapshot_due(datetime(2026, 12, 14, 0, 0, 0, tzinfo=NY))
    assert not is_monthly_snapshot_due(datetime(2026, 12, 12, 23, 59, 0, tzinfo=NY))


def test_net_worth_is_assets_less_debts_when_prices_available():
    class Result:
        def fetchone(self):
            return (Decimal("500.00"), Decimal("2500.00"), Decimal("1000.00"), 0)

    class Connection:
        def execute(self, query):
            assert "bank_accounts" in query
            assert '"401k_fund_snapshots"' in query
            assert "retirement_401k_totals" in query
            assert "market_prices" in query
            assert "debt_payments" in query
            return Result()

    totals = calculate_current_net_worth(Connection())
    assert totals["bank_total"] == Decimal("500.00")
    assert totals["investment_total"] == Decimal("2500.00")
    assert totals["debt_total"] == Decimal("1000.00")
    assert totals["net_worth"] == Decimal("2000.00")


def test_net_worth_is_incomplete_when_holding_price_is_missing():
    class Result:
        def fetchone(self):
            return (Decimal("500.00"), Decimal("1000.00"), Decimal("0.00"), 1)

    class Connection:
        def execute(self, query):
            return Result()

    totals = calculate_current_net_worth(Connection())
    assert totals["net_worth"] is None
    assert totals["missing_price_count"] == 1
