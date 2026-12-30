from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal


def test_account_summary_displays_current_values(client, monkeypatch):
    rows = [
        (
            1, "Roth IRA", "roth_ira", Decimal("100.00"),
            "VTI", Decimal("2.0000"), Decimal("400.00"),
            Decimal("250.0000"), "USD", datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc),
        ),
        (
            2, "HSA", "hsa", Decimal("50.00"),
            None, None, None, None, None, None,
        ),
    ]

    class FakeResult:
        def fetchall(self):
            return rows

    class FakeConnection:
        def execute(self, query):
            if 'FROM "401k_fund_snapshots"' in query:
                class RetirementResult:
                    def fetchall(self):
                        return [("Employee Pre-tax", Decimal("20168.97")),
                                ("Safe Harbor Company Match", Decimal("5000.00")),
                                ("Employee Roth", Decimal("2500.00"))]
                return RetirementResult()
            assert "market_prices" in query
            return FakeResult()

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr(
        "app.modules.reports.routes.get_pool",
        lambda: FakePool(),
    )

    response = client.get("/reports/summary")

    assert response.status_code == 200
    assert b"Roth IRA" in response.data
    assert b"VTI" in response.data
    assert b"$500.00" in response.data
    assert b"% of account" in response.data
    assert b"83.33%" in response.data
    assert b"HSA" in response.data
    assert b"$50.00" in response.data
    assert b"No holdings recorded" in response.data
    assert b"401(k) Holdings" in response.data
    assert b"Employee Pre-tax" in response.data
    assert b"$20,168.97" in response.data
    assert b"Safe Harbor Company Match" in response.data
    assert b"Employee Roth" in response.data
