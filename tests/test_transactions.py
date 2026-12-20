from contextlib import contextmanager
from datetime import date
from decimal import Decimal


def test_transactions_page_shows_account_names_and_ids(client, monkeypatch):
    accounts = [(7, "Roth IRA", Decimal("1500.00"))]
    recent = []

    class Result:
        def __init__(self, rows):
            self.rows = rows

        def fetchall(self):
            return self.rows

    class Connection:
        def execute(self, query, params=None):
            if "FROM accounts" in query:
                return Result(accounts)
            assert "FROM transactions" in query
            return Result(recent)

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.get("/transactions/")

    assert response.status_code == 200
    assert b"Roth IRA" in response.data
    assert b'value="7"' in response.data
    assert b'name="account_id"' in response.data
    assert b"Add a buy transaction" in response.data


def test_transaction_deducts_cash_and_inserts_using_account_id(client, monkeypatch):
    calls = []

    class Result:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

    class Connection:
        def execute(self, query, params=None):
            calls.append((query, params))
            if "UPDATE accounts" in query:
                return Result((7,))
            if "INSERT INTO transactions" in query:
                return Result((99,))
            raise AssertionError("Unexpected query")

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "7",
            "symbol": "vti",
            "quantity": "2.5",
            "price": "100.1234",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
    assert len(calls) == 2
    assert calls[0][1] == (Decimal("250.31"), 7, Decimal("250.31"))
    assert calls[1][1] == (7, "VTI", Decimal("2.5000"), Decimal("100.1234"), date(2026, 12, 20))


def test_transaction_rejects_insufficient_cash_without_insert(client, monkeypatch):
    calls = []

    class Result:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

    class Connection:
        def execute(self, query, params=None):
            calls.append(query)
            if "UPDATE accounts" in query:
                return Result(None)
            if "SELECT id FROM accounts" in query:
                return Result((7,))
            raise AssertionError("Transaction should not be inserted")

    class Pool:
        @contextmanager
        def connection(self):
            yield Connection()

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "7",
            "symbol": "VTI",
            "quantity": "10",
            "price": "100",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
    assert len(calls) == 2
    assert "INSERT INTO transactions" not in " ".join(calls)


def test_transaction_rejects_invalid_quantity_before_database(client, monkeypatch):
    class Pool:
        @contextmanager
        def connection(self):
            raise AssertionError("Database should not be called for invalid input")
            yield

    monkeypatch.setattr("app.modules.transactions.routes.get_pool", lambda: Pool())

    response = client.post(
        "/transactions/",
        data={
            "account_id": "7",
            "symbol": "VTI",
            "quantity": "0",
            "price": "100",
            "trade_date": "2026-12-20",
        },
    )

    assert response.status_code == 302
