"""Data assembly for the overall financial dashboard."""
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.services.net_worth import calculate_current_net_worth
from app.modules.budget.routes import _display_values

NEW_YORK = ZoneInfo("America/New_York")
ZERO = Decimal("0.00")


def calculate_net_worth_change(current_net_worth, comparison_value):
    """Return dollar and percentage change, handling negative baselines."""
    if current_net_worth is None or comparison_value is None:
        return None, None

    change = current_net_worth - comparison_value
    percentage = (
        change / abs(comparison_value) * Decimal("100")
        if comparison_value != ZERO else None
    )
    return change, percentage


def build_dashboard(connection, today=None):
    today = today or datetime.now(NEW_YORK).date()
    current = calculate_current_net_worth(connection)

    # MoM compares the live calculation with the latest saved snapshot.
    # YoY compares the live calculation with the saved snapshot from the
    # same calendar month in the prior year (for example, Dec 2026 vs Dec 2025).
    # Missing history is shown as unavailable, not zero.
    comparison_rows = connection.execute(
        """
        SELECT
          (SELECT net_worth FROM net_worth_history
           WHERE record_date <= %s::date
           ORDER BY record_date DESC LIMIT 1) AS previous_month,
          (SELECT net_worth FROM net_worth_history
           WHERE EXTRACT(YEAR FROM record_date) = EXTRACT(YEAR FROM %s::date) - 1
             AND EXTRACT(MONTH FROM record_date) = EXTRACT(MONTH FROM %s::date)
           ORDER BY record_date DESC LIMIT 1) AS previous_year;
        """,
        (today, today, today),
    ).fetchone()
    previous_month, previous_year = comparison_rows

    mom_change, mom_percent = calculate_net_worth_change(
        current["net_worth"], previous_month
    )
    yoy_change, yoy_percent = calculate_net_worth_change(
        current["net_worth"], previous_year
    )

    holdings_rows = connection.execute(
        """
        WITH account_positions AS (
          SELECT UPPER(BTRIM(t.symbol)) AS symbol,
                 SUM(t.quantity) AS shares,
                 mp.current_price AS price
          FROM transactions t
          LEFT JOIN market_prices mp ON UPPER(BTRIM(mp.symbol)) = UPPER(BTRIM(t.symbol))
          GROUP BY UPPER(BTRIM(t.symbol)), mp.current_price
        ),
        latest_401k AS (
          SELECT MAX(snapshot_date) AS snapshot_date FROM "401k_fund_snapshots"
        ),
        retirement_positions AS (
          SELECT UPPER(BTRIM(h.symbol)) AS symbol,
                 SUM(h.quantity) AS shares,
                 f.price
          FROM "401k_fund_snapshots" f
          JOIN "401k_holdings" h
            ON h.snapshot_date = f.snapshot_date AND h.symbol = f.symbol
          JOIN latest_401k l ON l.snapshot_date = f.snapshot_date
          GROUP BY UPPER(BTRIM(h.symbol)), f.price
        ),
        combined AS (
          SELECT symbol, shares, price FROM account_positions
          UNION ALL
          SELECT symbol, shares, price FROM retirement_positions
        )
        SELECT symbol, SUM(shares) AS shares,
               CASE WHEN COUNT(*) FILTER (WHERE price IS NULL OR price <= 0) = 0
                    THEN MAX(price) ELSE NULL END AS price
        FROM combined
        GROUP BY symbol
        ORDER BY symbol;
        """
    ).fetchall()

    stock_holdings = []
    total_invested = ZERO
    missing_stock_prices = 0
    for symbol, shares, price in holdings_rows:
        if price is None:
            missing_stock_prices += 1
            market_value = None
        else:
            market_value = shares * price
            total_invested += market_value
        stock_holdings.append({
            "symbol": symbol,
            "shares": shares,
            "price": price,
            "market_value": market_value,
        })

    # Reuse the exact bank-account total used by the existing net-worth report.
    bank_total = current["bank_total"]

    utility_average = connection.execute(
        """
        SELECT AVG(water + electric + gas + internet + sewer)
        FROM utilities_bills
        WHERE water IS NOT NULL AND electric IS NOT NULL AND gas IS NOT NULL
          AND internet IS NOT NULL AND sewer IS NOT NULL;
        """
    ).fetchone()[0]

    budget_rows = connection.execute(
        """SELECT name, category_type, amount, frequency
           FROM budget_categories WHERE is_active = TRUE
           ORDER BY sort_order, id;"""
    ).fetchall()
    outflow = []
    for name, category_type, amount, frequency in budget_rows:
        if category_type != "expense":
            continue
        monthly_amount = _display_values(amount, frequency)["monthly"]
        if monthly_amount > ZERO:
            outflow.append({"name": name, "amount": monthly_amount})
    outflow_total = sum((item["amount"] for item in outflow), ZERO)

    return {
        "today": today,
        "current": current,
        "mom_change": mom_change,
        "mom_percent": mom_percent,
        "yoy_change": yoy_change,
        "yoy_percent": yoy_percent,
        "bank_total": bank_total,
        "total_invested": total_invested,
        "missing_stock_prices": missing_stock_prices,
        "stock_holdings": stock_holdings,
        "utility_average": utility_average,
        "outflow": outflow,
        "outflow_total": outflow_total,
    }
