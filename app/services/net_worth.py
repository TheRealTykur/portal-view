"""Net worth calculation and monthly historical snapshot helpers."""
from datetime import datetime, time as clock_time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
SNAPSHOT_DAY = 13
SNAPSHOT_TIME = clock_time(23, 59)

CURRENT_NET_WORTH_SQL = """
WITH holdings AS (
    SELECT account_id, UPPER(BTRIM(symbol)) AS symbol, SUM(quantity) AS shares
    FROM transactions
    GROUP BY account_id, UPPER(BTRIM(symbol))
),
account_values AS (
    SELECT
        a.id,
        a.cash_balance,
        COALESCE(
            SUM(h.shares * mp.current_price)
            FILTER (WHERE h.symbol IS NOT NULL AND mp.current_price > 0),
            0
        ) AS holdings_value,
        COUNT(*) FILTER (
            WHERE h.symbol IS NOT NULL
              AND (mp.current_price IS NULL OR mp.current_price <= 0)
        ) AS missing_price_count
    FROM accounts AS a
    LEFT JOIN holdings AS h ON h.account_id = a.id
    LEFT JOIN market_prices AS mp ON UPPER(BTRIM(mp.symbol)) = h.symbol
    GROUP BY a.id, a.cash_balance
),
latest_401k_snapshot AS (
    SELECT MAX(snapshot_date) AS snapshot_date
    FROM "401k_fund_snapshots"
),
retirement_401k_totals AS (
    SELECT COALESCE(SUM(h.quantity * f.price), 0) AS total
    FROM "401k_fund_snapshots" AS f
    JOIN "401k_holdings" AS h
      ON h.snapshot_date = f.snapshot_date AND h.symbol = f.symbol
    JOIN latest_401k_snapshot AS latest
      ON latest.snapshot_date = f.snapshot_date
),
investment_totals AS (
    SELECT
        COALESCE(SUM(cash_balance + holdings_value), 0)
            + (SELECT total FROM retirement_401k_totals) AS investment_total,
        COALESCE(SUM(missing_price_count), 0)::INTEGER AS missing_price_count
    FROM account_values
),
bank_totals AS (
    SELECT COALESCE(SUM(cash_balance), 0) AS bank_total FROM bank_accounts
),
debt_totals AS (
    SELECT COALESCE(
        SUM(COALESCE(latest.loan_balance, d.original_loan_amount)), 0
    ) AS debt_total
    FROM debts AS d
    LEFT JOIN LATERAL (
        SELECT dp.loan_balance
        FROM debt_payments AS dp
        WHERE dp.debt_id = d.id
        ORDER BY dp.payment_date DESC, dp.created_at DESC, dp.id DESC
        LIMIT 1
    ) AS latest ON TRUE
)
SELECT
    bank_totals.bank_total,
    investment_totals.investment_total,
    debt_totals.debt_total,
    investment_totals.missing_price_count
FROM bank_totals
CROSS JOIN investment_totals
CROSS JOIN debt_totals;
"""

SNAPSHOT_EXISTS_SQL = """
SELECT 1 FROM net_worth_history WHERE record_date = %s;
"""
INSERT_SNAPSHOT_SQL = """
INSERT INTO net_worth_history (record_date, net_worth)
VALUES (%s, %s)
ON CONFLICT (record_date) DO NOTHING
RETURNING record_date;
"""


def eastern_now(now=None):
    if now is None:
        return datetime.now(NEW_YORK)
    if now.tzinfo is None:
        return now.replace(tzinfo=NEW_YORK)
    return now.astimezone(NEW_YORK)


def is_monthly_snapshot_due(now=None):
    local_now = eastern_now(now)
    return (
        local_now.day == SNAPSHOT_DAY
        and local_now.time().replace(tzinfo=None) >= SNAPSHOT_TIME
    )


def calculate_current_net_worth(connection):
    row = connection.execute(CURRENT_NET_WORTH_SQL).fetchone()
    bank_total, investment_total, debt_total, missing_price_count = row
    missing_price_count = int(missing_price_count or 0)
    net_worth = None
    if missing_price_count == 0:
        net_worth = bank_total + investment_total - debt_total
    return {
        "bank_total": bank_total,
        "investment_total": investment_total,
        "debt_total": debt_total,
        "missing_price_count": missing_price_count,
        "net_worth": net_worth,
    }


def maybe_take_monthly_snapshot(connection, now=None):
    local_now = eastern_now(now)
    if not is_monthly_snapshot_due(local_now):
        return {"status": "not_due"}

    snapshot_date = local_now.date()
    existing = connection.execute(SNAPSHOT_EXISTS_SQL, (snapshot_date,)).fetchone()
    if existing:
        return {"status": "already_recorded", "record_date": snapshot_date}

    totals = calculate_current_net_worth(connection)
    if totals["missing_price_count"]:
        return {
            "status": "waiting_for_prices",
            "missing_price_count": totals["missing_price_count"],
        }

    inserted = connection.execute(
        INSERT_SNAPSHOT_SQL, (snapshot_date, totals["net_worth"])
    ).fetchone()
    if inserted:
        return {
            "status": "saved",
            "record_date": snapshot_date,
            "net_worth": totals["net_worth"],
        }
    return {"status": "already_recorded", "record_date": snapshot_date}
