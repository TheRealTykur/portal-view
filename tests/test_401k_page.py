from contextlib import contextmanager
from datetime import date
from decimal import Decimal


def test_401k_holdings_page_displays_latest_snapshot(client, monkeypatch):
    class FakeResult:
        def __init__(self, rows):
            self.rows = rows
        def fetchall(self):
            return self.rows

    class FakeConnection:
        def execute(self, query, params=None):
            if "SELECT DISTINCT snapshot_date" in query:
                return FakeResult([(date(2026, 12, 23),)])
            assert 'FROM "401k_fund_snapshots" AS f' in query
            return FakeResult([
                ("SWPPX", "Schwab S&P 500 Index", Decimal("18.73"),
                 Decimal("517.580"), Decimal("271.838"), Decimal("170.526"),
                 Decimal("75.216"), Decimal("9694.28"))
            ])

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())
    response = client.get("/accounts/401k")
    assert response.status_code == 200
    assert b"401(k) Holdings" in response.data
    assert b"SWPPX" in response.data
    assert b"$9,694.28" in response.data
    assert b"Employee Pre-tax" in response.data
    assert b"Market value is calculated" in response.data
