from contextlib import contextmanager
from datetime import date
from decimal import Decimal


def test_transactions_page_shows_form_and_account_name(client, monkeypatch):
    account_rows = [(42, "Roth IRA", Decimal("5000.00"))]

    class Result:
        def __init__(self, rows):
            self.rows = rows

        def fetchall(self):
            return self.rows

    class Connection:
        def execute(self, query, params=None):
            if "FROM accounts" in query:
                return Result(account_rows)
            if "FROM transactions" in query:
                return Result([])
            raise AssertionError(f"Unexpected query: {query}")

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.get("/transactions/")

    assert response.status_code == 200
    assert b"Enter a purchase" in response.data
    assert b"Roth IRA" in response.data
    assert b'value="42"' in response.data
    assert b'name="account_id"' in response.data
    assert b"Recent transactions" in response.data


def test_purchase_deducts_cash_and_inserts_transaction_atomically(client, monkeypatch):
    calls = []

    class Result:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

    class Connection:
        @contextmanager
        def transaction(self):
            calls.append(("transaction", "begin"))
            try:
                yield
            except Exception:
                calls.append(("transaction", "rollback"))
                raise
            else:
                calls.append(("transaction", "commit"))

        def execute(self, query, params=None):
            calls.append((query, params))
            if "UPDATE accounts" in query:
                return Result((42,))
            if "INSERT INTO transactions" in query:
                return Result((99,))
            raise AssertionError(f"Unexpected query: {query}")

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "42",
            "symbol": "vti",
            "quantity": "2.5",
            "price": "100.1250",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
    debit = next(call for call in calls if isinstance(call[0], str) and "UPDATE accounts" in call[0])
    insert = next(call for call in calls if isinstance(call[0], str) and "INSERT INTO transactions" in call[0])
    assert debit[1] == (Decimal("250.31"), 42, Decimal("250.31"))
    assert insert[1] == (42, "VTI", Decimal("2.5000"), Decimal("100.1250"), date(2026, 12, 20))
    assert calls.index(debit) < calls.index(insert)
    assert calls[-1] == ("transaction", "commit")


def test_purchase_with_insufficient_cash_does_not_insert(client, monkeypatch):
    calls = []

    class Result:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

    class Connection:
        @contextmanager
        def transaction(self):
            yield

        def execute(self, query, params=None):
            calls.append(query)
            if "UPDATE accounts" in query:
                return Result(None)
            if "SELECT id FROM accounts" in query:
                return Result((42,))
            raise AssertionError(f"Unexpected query: {query}")

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "42",
            "symbol": "VTI",
            "quantity": "100",
            "price": "100",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
    assert not any("INSERT INTO transactions" in query for query in calls)


def test_invalid_purchase_is_rejected_before_database_access(client, monkeypatch):
    class Pool:
        @contextmanager
        def connection(self):
            raise AssertionError("Database should not be called for invalid input")
            yield

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "42",
            "symbol": "VTI",
            "quantity": "0",
            "price": "100",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
