# Brokerage Transactions Schema

PostgreSQL schema for tracking buys across multiple investment accounts (Roth IRA, Brokerage, HSA, and any accounts added later).

## Overview

```
accounts 1 ──────< transactions >────── 1 market_prices

bank_accounts (independent cash-account register)
```

- One **account** has many **transactions**.
- Each transaction belongs to exactly one account, enforced by a foreign key.
- Each ticker has one current-price row in `market_prices`; many transactions can reference the same ticker symbol.
- Adding a new account is a single `INSERT`. No schema change is needed.

---

## Tables

### `accounts`

| Column         | Type            | Constraints                          | Notes                                              |
|----------------|-----------------|--------------------------------------|----------------------------------------------------|
| `id`           | `SERIAL`        | Primary key                          | Auto-generated                                     |
| `name`         | `TEXT`          | `NOT NULL`, `UNIQUE`                 | Display name, e.g. `Roth IRA`                      |
| `account_type` | `TEXT`          | `NOT NULL`                           | Grouping key, e.g. `roth_ira`, `brokerage`, `hsa`  |
| `cash_balance` | `NUMERIC(18,2)` | `NOT NULL`, default `0`, `>= 0`      | Uninvested cash currently in the account           |


### `bank_accounts`

This table is separate from brokerage `accounts`. It tracks manually maintained bank-account balances.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `INTEGER IDENTITY` | Primary key | Auto-generated |
| `account_name` | `TEXT` | `NOT NULL` | Editable display name |
| `account_last4` | `CHAR(4)` | `NOT NULL`, exactly four digits | Stable account identifier; not unique because different banks can share the same last four digits |
| `cash_balance` | `NUMERIC(18,2)` | `NOT NULL`, default `0` | Manually updated cash balance; negative values are allowed for overdrafts |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL`, default `NOW()` | Row creation time |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL`, default `NOW()` | Last application update time |

A database trigger prevents `account_last4` from being changed after insertion. The Bank Accounts page permits edits to `account_name` and `cash_balance` only.

### `transactions`

| Column       | Type            | Constraints                              | Notes                              |
|--------------|-----------------|------------------------------------------|------------------------------------|
| `id`         | `SERIAL`        | Primary key                              | Auto-generated                     |
| `account_id` | `INTEGER`       | `NOT NULL`, FK to `accounts(id)`         | Which account made the buy         |
| `symbol`     | `TEXT`          | `NOT NULL`                               | Ticker, e.g. `VTI`                 |
| `quantity`   | `NUMERIC(18,4)` | `NOT NULL`, `> 0`                        | Shares bought (fractional allowed) |
| `price`      | `NUMERIC(18,4)` | `NOT NULL`, `>= 0`                       | Price per share                    |
| `trade_date` | `DATE`          | `NOT NULL`                               | Date of the buy                    |
| `created_at` | `TIMESTAMPTZ`   | `NOT NULL`, default `now()`              | Row creation time                  |

Indexes: `idx_transactions_account_id` on `account_id`, `idx_transactions_symbol` on `symbol`.


### `market_prices`

| Column             | Type            | Constraints                          | Notes                                                    |
|--------------------|-----------------|--------------------------------------|----------------------------------------------------------|
| `id`               | `SERIAL`        | Primary key                          | Auto-generated                                           |
| `symbol`           | `TEXT`          | `NOT NULL`, `UNIQUE`, uppercase      | Stock ticker, e.g. `AAPL`, `MSFT`                        |
| `current_price`    | `NUMERIC(18,4)` | `NOT NULL`, `>= 0`                   | Most recently retrieved market price                    |
| `currency_code`    | `CHAR(3)`       | `NOT NULL`, default `'USD'`          | Currency of the quoted price                             |
| `price_updated_at` | `TIMESTAMPTZ`   | `NOT NULL`, default `NOW()`          | Timestamp of the last successful price update            |
| `created_at`       | `TIMESTAMPTZ`   | `NOT NULL`, default `NOW()`          | Timestamp when the ticker was first added                |

---

## Create the schema

```sql
CREATE TABLE IF NOT EXISTS accounts (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    account_type  TEXT NOT NULL,
    cash_balance  NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (cash_balance >= 0)
);

CREATE TABLE IF NOT EXISTS transactions (
    id          SERIAL PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    symbol      TEXT NOT NULL,
    quantity    NUMERIC(18,4) NOT NULL CHECK (quantity > 0),
    price       NUMERIC(18,4) NOT NULL CHECK (price >= 0),
    trade_date  DATE NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_transactions_account_id ON transactions(account_id);
CREATE INDEX IF NOT EXISTS idx_transactions_symbol ON transactions(symbol);


CREATE TABLE IF NOT EXISTS bank_accounts (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_name    TEXT NOT NULL,
    account_last4   CHAR(4) NOT NULL CHECK (account_last4 ~ '^[0-9]{4}$'),
    cash_balance    NUMERIC(18,2) NOT NULL DEFAULT 0.00,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE OR REPLACE FUNCTION prevent_bank_account_last4_change()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.account_last4 IS DISTINCT FROM OLD.account_last4 THEN
        RAISE EXCEPTION 'Bank account last four digits cannot be changed';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_bank_account_last4_immutable ON bank_accounts;
CREATE TRIGGER trg_bank_account_last4_immutable
BEFORE UPDATE ON bank_accounts
FOR EACH ROW
EXECUTE FUNCTION prevent_bank_account_last4_change();

CREATE TABLE IF NOT EXISTS market_prices (
    id               SERIAL PRIMARY KEY,
    symbol           TEXT NOT NULL UNIQUE CHECK (symbol = UPPER(symbol)),
    current_price    NUMERIC(18,4) NOT NULL CHECK (current_price >= 0),
    currency_code    CHAR(3) NOT NULL DEFAULT 'USD',
    price_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### Adding `cash_balance` to an existing `accounts` table

```sql
ALTER TABLE accounts
    ADD COLUMN IF NOT EXISTS cash_balance NUMERIC(18,2) NOT NULL DEFAULT 0
    CHECK (cash_balance >= 0);
```

---

## Examples

### Add an account

```sql
INSERT INTO accounts (name, account_type, cash_balance)
VALUES ('Roth IRA', 'roth_ira', 1000.00);

-- Several at once, safe to re-run
INSERT INTO accounts (name, account_type) VALUES
    ('Brokerage', 'brokerage'),
    ('HSA',       'hsa')
ON CONFLICT (name) DO NOTHING;
```

### Add a bank account

```sql
INSERT INTO bank_accounts (account_name, account_last4, cash_balance)
VALUES ('Primary Checking', '1234', 2500.00);
```

### Add a transaction (a buy)

The account is looked up by name, so you never hardcode IDs:

```sql
INSERT INTO transactions (account_id, symbol, quantity, price, trade_date)
SELECT id, 'VTI', 10, 245.50, '2026-12-14'
FROM accounts
WHERE name = 'Roth IRA';
```

### Add a transaction and deduct the cash in one step

`cash_balance` is a stored value, so it only stays correct if you update it whenever cash moves. Wrapping the buy and the deduction in one transaction keeps them in sync. If the account lacks the cash, the `CHECK` constraint fails and the whole thing rolls back.

```sql
BEGIN;

INSERT INTO transactions (account_id, symbol, quantity, price, trade_date)
SELECT id, 'VTI', 10, 245.50, '2026-12-14'
FROM accounts
WHERE name = 'Roth IRA';

UPDATE accounts
SET cash_balance = cash_balance - (10 * 245.50)
WHERE name = 'Roth IRA';

COMMIT;
```

### Deposit cash

```sql
UPDATE accounts
SET cash_balance = cash_balance + 500.00
WHERE name = 'Brokerage';
```

---

## Useful queries

### All transactions with account names

```sql
SELECT a.name, t.symbol, t.quantity, t.price, t.trade_date
FROM transactions t
JOIN accounts a ON a.id = t.account_id
ORDER BY t.trade_date DESC;
```

### Holdings per account

```sql
SELECT a.name,
       t.symbol,
       SUM(t.quantity)                                   AS shares,
       ROUND(SUM(t.quantity * t.price) / SUM(t.quantity), 4) AS avg_cost
FROM transactions t
JOIN accounts a ON a.id = t.account_id
GROUP BY a.name, t.symbol
ORDER BY a.name, t.symbol;
```

### Cash and total invested per account

```sql
SELECT a.name,
       a.cash_balance,
       COALESCE(SUM(t.quantity * t.price), 0) AS total_invested
FROM accounts a
LEFT JOIN transactions t ON t.account_id = a.id
GROUP BY a.id, a.name, a.cash_balance
ORDER BY a.name;
```

---

### Account summary with current market value

```sql
WITH holdings AS (
    SELECT
        account_id,
        UPPER(BTRIM(symbol)) AS symbol,
        SUM(quantity) AS shares
    FROM transactions
    GROUP BY account_id, UPPER(BTRIM(symbol))
)
SELECT
    a.name,
    a.cash_balance,
    h.symbol,
    h.shares,
    mp.current_price,
    h.shares * mp.current_price AS current_holding_value,
    mp.price_updated_at
FROM accounts AS a
LEFT JOIN holdings AS h ON h.account_id = a.id
LEFT JOIN market_prices AS mp ON UPPER(BTRIM(mp.symbol)) = h.symbol
ORDER BY a.name, h.symbol;
```

## Notes

- **Money types:** `NUMERIC` is used for all money to avoid floating-point rounding errors.
- **Market prices:** `market_prices` stores the latest cached quote per ticker. The web application populates missing ticker rows from `transactions` and updates prices through Yahoo Finance using `yfinance`. A zero price is used only as an initial placeholder until the first successful update.
- **Price freshness:** Yahoo Finance data accessed through `yfinance` is unofficial and may be delayed or unavailable. `price_updated_at` records when the application last successfully refreshed the stored price.
- **Foreign key protection:** an account with transactions can't be deleted, and a transaction can't reference an account that doesn't exist.
- **Bank accounts:** `bank_accounts` is separate from brokerage accounts. Balances and display names are updated manually on `/accounts/bank`; last-four digits are protected by a database trigger.
- **Buys only:** the schema has no sell side yet. To add sells later, add a `side` column (`'buy'` or `'sell'`) rather than using negative quantities. Dividends and fees are cleaner in their own tables.
- **Cash drift:** if you ever insert a transaction without adjusting `cash_balance`, the two will disagree. A trigger on `transactions` can automate the deduction if you want that guarantee.
