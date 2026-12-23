from contextlib import contextmanager
from decimal import Decimal


def test_bank_accounts_page_lists_accounts(client, monkeypatch):
    rows = [(1, "Primary Checking", "1234", Decimal("2500.00"))]

    class FakeResult:
        def fetchall(self):
            return rows

    class FakeConnection:
        def execute(self, query, params=None):
            assert "FROM bank_accounts" in query
            assert "account_last4 <> '4010'" in query
            return FakeResult()

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())

    response = client.get("/accounts/bank")

    assert response.status_code == 200
    assert b"Primary Checking" in response.data
    assert b"1234" in response.data
    assert b"2500.00" in response.data
    assert b"Bank Accounts" in response.data


def test_bank_account_update_changes_cash_only(client, monkeypatch):
    captured = {}

    class FakeResult:
        rowcount = 1

    class FakeConnection:
        def execute(self, query, params=None):
            captured["query"] = query
            captured["params"] = params
            return FakeResult()

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())

    response = client.post(
        "/accounts/bank/7/update",
        data={"cash_balance": "1250.75"},
    )

    assert response.status_code == 302
    assert captured["params"] == (Decimal("1250.75"), 7)
    assert "account_last4" not in captured["query"]


def test_bank_account_update_rejects_invalid_balance(client, monkeypatch):
    class FakePool:
        @contextmanager
        def connection(self):
            raise AssertionError("Database should not be called for invalid input")
            yield

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())

    response = client.post(
        "/accounts/bank/7/update",
        data={"cash_balance": "not-a-number"},
    )

    assert response.status_code == 302


def test_401k_account_update_changes_balance_only(client, monkeypatch):
    captured = {}

    class FakeResult:
        rowcount = 1

    class FakeConnection:
        def execute(self, query, params=None):
            captured["query"] = query
            captured["params"] = params
            assert 'UPDATE "401k"' in query
            return FakeResult()

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())

    response = client.post(
        "/accounts/401k/10/update",
        data={"cash_balance": "20168.97"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/accounts/401k")
    assert captured["params"] == (Decimal("20168.97"), 10)


def test_401k_accounts_page_lists_editable_accounts(client, monkeypatch):
    rows = [
        (10, "Employee Pre-tax", Decimal("20168.97")),
        (11, "Safe Harbor Company Match", Decimal("5000.00")),
        (12, "Employee Roth", Decimal("2500.00")),
    ]

    class FakeResult:
        def fetchall(self):
            return rows

    class FakeConnection:
        def execute(self, query):
            assert 'FROM "401k"' in query
            return FakeResult()

    class FakePool:
        @contextmanager
        def connection(self):
            yield FakeConnection()

    monkeypatch.setattr("app.modules.accounts.routes.get_pool", lambda: FakePool())

    response = client.get("/accounts/401k")

    assert response.status_code == 200
    assert b"401(k) Accounts" in response.data
    assert b"Employee Pre-tax" in response.data
    assert b"Safe Harbor Company Match" in response.data
    assert b"Employee Roth" in response.data
    assert b"20168.97" in response.data
    assert b"name=\"cash_balance\"" in response.data
