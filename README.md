# Finance Web

A modular Flask dashboard hosted on the UGREEN NAS and connected to an existing PostgreSQL database.

## Current functionality

- Flask application factory and PostgreSQL connection pool using psycopg 3.
- Database health check at `/health`.
- Configurable grouped navigation and dashboard tiles.
- Account Summary showing brokerage account cash, holdings, market prices, and total account value.
- 401(k) holdings snapshots by fund and contribution type, included in investment assets and net worth.
- Bank Accounts page for manually tracking ordinary bank-account names, last four digits, and editable cash balances; accounts marked with last four digits `4010` were historically moved into the old 401(k) balance table.
- Transactions page for recording investment purchases, viewing recent entries, and deducting purchase costs from brokerage account cash.
- Market prices are collected by the separate Schwab bots repository's db-scribe service.
- Net Worth report with monthly historical snapshots and a current calculated value.
- Utilities page for monthly water, electric, gas, internet, and sewer bills, with editable history, a combined trend chart, and an average based only on complete months.
- Separate monthly snapshotter service scheduled for the 13th at 11:59 PM Eastern.
- Market prices are cached in PostgreSQL; the dashboard reads cached prices from PostgreSQL and does not call the Schwab API on page loads.

## Database requirements

The application expects these tables to exist before use:

- `accounts`
- `transactions`
- `market_prices`
- `bank_accounts`
- `"401k_fund_snapshots"`
- `"401k_holdings"`
- `debts`
- `debt_payments`
- `net_worth_history`
- `utilities_bills`

The application does not create or migrate database tables. Create the tables using the SQL schema documented separately. For an existing database, run `migrations/003_create_utilities_bills.sql` once before deploying this version. For an existing database that currently has the manually maintained `"401k"` table, run `migrations/002_create_401k_holdings.sql` once before deploying this version. It renames that table to `"401k_legacy_balances"` to preserve its data, then creates the holdings snapshot tables. The older `001_create_401k_and_move_4010.sql` migration is only needed for installations that have not yet moved `4010` bank-account rows into the old `"401k"` table. Then run migration 002. 

The `market_prices` table must have a unique `symbol` and the columns `current_price`, `currency_code`, and `price_updated_at`. Db-scribe inserts a placeholder row with a zero price for any ticker found in `transactions` but missing from `market_prices`. A successful Schwab quote replaces that placeholder.

## Market-price updates

Market prices are maintained by **db-scribe in the separate Schwab bots
repository**, not by this Flask application. Db-scribe uses the Schwab API to:

- Refresh current quote prices every 15 minutes during regular U.S. equity
  market hours.
- Store the latest completed daily close after 4:15 p.m. Eastern, including
  the trading date.
- Use Schwab's dated NAV quote for mutual funds when a daily historical candle
  is not available.

The collector writes to the existing `market_prices` table. It creates a
placeholder row for transaction symbols that do not yet have a price. Equity
and ETF daily closes use Schwab daily price-history candles. Schwab does not
provide historical candles for mutual funds; if a dated NAV is unavailable,
the existing closing price is retained and db-scribe logs a warning.

The finance application no longer runs a market-price updater and no longer
depends on `yfinance`. The db-scribe container must be configured to connect to
the same PostgreSQL database used by this application. Do not run a second
market-price collector against the same table.

## Configure

1. Set the database connection values in `.env`.
2. Set a unique, long `FLASK_SECRET_KEY`.
3. Confirm the NAS PostgreSQL service accepts connections from Docker containers.
4. Confirm all required tables exist in PostgreSQL, including `"401k_fund_snapshots"` and `"401k_holdings"`.

Do not commit `.env` to Git.

## Deploy through the UGREEN Docker interface

The Compose configuration defines two services:

- `finance-web`: the Flask/Gunicorn website, exposed on port `5000`.
- `net-worth-snapshotter`: a background process that checks the monthly snapshot schedule using `python -m app.services.net_worth_snapshotter`.

Both services use the same image and `.env` configuration. Market-price collection is handled by db-scribe in the separate Schwab bots Compose project. Update/redeploy this finance project in the UGREEN Docker interface using the updated project files and Compose configuration. Both services should be running.

Open the dashboard at `http://NAS_IP:5000`. The Bank Accounts page is available under Entries at `/accounts/bank`. The 401(k) Holdings page is available under Entries at `/accounts/401k`. The Transactions page is available under Entries at `/transactions/`. The Utilities page is available under Entries at `/utilities/`. The unused Brokerage Accounts navigation item is hidden; its existing database objects and code are retained.

## Price and account-value behavior

For each account, the summary calculates:

`cash_balance + sum(shares held * current market price)`

The current schema records buys only. Holdings are therefore calculated by summing purchased quantities per account and ticker. If any holding has no valid market price yet, the account total is marked incomplete rather than presenting a misleading partial total. The individual holding remains visible with an unavailable price.

The displayed holding price is `current_price`, the latest Schwab quote retrieved during market hours. The separately stored `closing_price` and `closing_price_date` retain the latest completed daily close. Schwab quote availability and entitlements determine whether prices are real-time or delayed. The page can be refreshed to read the latest values already stored in PostgreSQL.

## Bank Accounts page

The Bank Accounts page reads from the separate `bank_accounts` table and excludes records marked `4010`. Add ordinary bank accounts manually in PostgreSQL, then visit `/accounts/bank` to edit cash balances. The last four digits are displayed but cannot be edited in the application; a PostgreSQL trigger also prevents changing them directly. Different accounts may share the same last four digits, so that column is not unique. Cash balances allow negative values to represent overdrafts.

## 401(k) holdings snapshots

The 401(k) page (`/accounts/401k`) displays the most recently imported holdings
snapshot, fund prices, quantities by contribution type, and calculated market
values. Market value is quantity multiplied by price. The Account Summary and
Net Worth reports use the latest snapshot. Historical snapshots remain
available from the date selector.

For an existing database, run `migrations/002_create_401k_holdings.sql` once.
It renames the previous manually maintained `"401k"` table to
`"401k_legacy_balances"` to preserve the old values, then creates
`"401k_fund_snapshots"` and `"401k_holdings"`.

To create an import, run:

```bash
python scripts/import_401k_holdings.py Schwab-401k-Holdings.csv --date 2026-12-23
```

The script writes a `.sql` file beside the CSV. Review and execute that SQL
in PostgreSQL. Each CSV is treated as a complete snapshot. Re-importing a date
already present in the database raises an error; use a new date for each
biweekly update. The importer reads fund name, symbol, price, contribution
category, and quantity. It ignores Election, Market Value, and Percent of
Account. Market values are calculated by the application from quantity ×
price. Funds or contribution categories absent from a later CSV do not carry
forward from an earlier snapshot.

## Project structure additions

```text
app/
  modules/
    reports/
      routes.py
    accounts/
      routes.py
  services/
    price_updater.py
  templates/
    reports/
      account_summary.html
    accounts/
      bank_accounts.html
```

## Security notes

- Keep the application on your trusted LAN initially.
- Do not expose port 5000 directly to the public internet.
- Use a dedicated PostgreSQL application role with only the required permissions when practical.
- Set `FLASK_SECRET_KEY` in `.env`; do not use the development fallback in production.


## Transactions page

The Transactions page records buy transactions in the existing `transactions` table. The account dropdown displays the brokerage account name and available cash but submits the corresponding `accounts.id`. The form accepts a ticker symbol, share quantity, price per share, and trade date. Symbols are normalized to uppercase. Quantity and price support four decimal places, matching the database schema.

When a purchase is submitted, the application deducts the purchase total from `accounts.cash_balance` and inserts the transaction inside one PostgreSQL transaction. The cash deduction is rounded to cents because `cash_balance` is `NUMERIC(18,2)`; the transaction quantity and price retain four-decimal precision. If the account does not exist, has insufficient cash, or the insert fails, the database transaction is rolled back. The page displays the 50 most recent transactions. The current schema supports buys only.

## Debt tracking

Two additional modules are available under **Entries**:

- **Debts** (`/debts/`) stores each loan's name, account number, recurring payment day (1–31), opening date, maturity date, original principal, term in months, annual interest rate, and scheduled payment amount. Existing debt records can be updated with the Edit control.
- **Debt Payments** (`/debt-payments/`) records the debt, payment date, principal paid, interest paid, and resulting outstanding principal balance.

The payment form displays debt names but submits the corresponding `debts.id`. The application calculates `loan_balance` automatically by subtracting the principal portion from the most recently recorded balance (or the original loan amount for the first payment). Interest does not reduce principal. Payments cannot be backdated ahead of a newer recorded payment, and principal cannot exceed the outstanding balance. The debt row is locked while a payment is recorded to prevent concurrent submissions from calculating against the same old balance.

For a new database, execute `DEBT_TABLES.sql` once. If the debt tables already exist, execute `DEBT_COLUMNS_MIGRATION.sql` once to add the account-number and payment-day columns. The application does not create or migrate tables automatically. The current implementation records payment history; it does not connect debt payments to bank-account cash balances or automatically calculate amortization schedules.


## Debt tracking schema update

The Debts page now stores an account number (`TEXT`) and recurring payment day (`SMALLINT`, 1–31). For an existing database, run `DEBT_COLUMNS_MIGRATION.sql` once. Existing debt rows can then be completed from the **Edit** control on the Debts page. New debt records require both fields.


## Net Worth Report

The Reports menu includes a Net Worth report. Current net worth is calculated
as all bank account balances plus cash and current holdings value across all
investment accounts, less the latest outstanding principal balance for every
debt.

The report provides an All Time / year filter and a date-versus-amount bar
chart. Historical bars come from `net_worth_history`; the current bar is
calculated when the report is opened or refreshed.

### Monthly snapshots

Run `NET_WORTH_HISTORY.sql` once against PostgreSQL before deploying this
feature. Docker Compose includes a separate `finance-net-worth-snapshotter`
service. It records one snapshot on the 13th of each month at 11:59 PM
`America/New_York` time.

A snapshot is skipped if any investment holding is missing a usable current
market price. The service checks every 15 seconds and uses the date as the
primary key to prevent duplicate snapshots. Historical data begins
accumulating after deployment.

## Utilities

The Utilities page stores one row per calendar month in `utilities_bills`. The `bill_month` value is the first day of the represented month and is unique, preventing duplicate month entries. When adding a new row, the user selects a month and the application applies the current Eastern calendar year. When editing an older row, its year is retained while the month can be changed. Individual utility amounts may be left blank while a month is being completed; at least one amount is required to save.

The monthly total is calculated from the amounts present in that row. The Average monthly total metric includes only complete rows where water, electric, gas, internet, and sewer are all populated. The combined line chart plots each utility as a separate series across all recorded months.

Run `migrations/003_create_utilities_bills.sql` once against the PostgreSQL database before deploying the Utilities page.
