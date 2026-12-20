from decimal import Decimal

from flask import render_template

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.reports import bp


ACCOUNT_SUMMARY_SQL = """
    SELECT
        a.id,
        a.name,
        a.account_type,
        a.cash_balance,
        h.symbol,
        h.shares,
        h.total_cost,
        mp.current_price,
        mp.currency_code,
        mp.price_updated_at
    FROM accounts AS a
    LEFT JOIN (
        SELECT
            account_id,
            UPPER(BTRIM(symbol)) AS symbol,
            SUM(quantity) AS shares,
            SUM(quantity * price) AS total_cost
        FROM transactions
        GROUP BY account_id, UPPER(BTRIM(symbol))
    ) AS h ON h.account_id = a.id
    LEFT JOIN market_prices AS mp
        ON UPPER(BTRIM(mp.symbol)) = h.symbol
    ORDER BY a.name, h.symbol;
"""


@bp.get("/summary")
def summary():
    """Display each account's cash, holdings, and current market value."""
    with get_pool().connection() as connection:
        rows = connection.execute(ACCOUNT_SUMMARY_SQL).fetchall()

    accounts_by_id = {}

    for row in rows:
        (
            account_id,
            name,
            account_type,
            cash_balance,
            symbol,
            shares,
            total_cost,
            current_price,
            currency_code,
            price_updated_at,
        ) = row

        if account_id not in accounts_by_id:
            accounts_by_id[account_id] = {
                "id": account_id,
                "name": name,
                "account_type": account_type,
                "cash_balance": cash_balance or Decimal("0"),
                "holdings": [],
                "holdings_value": Decimal("0"),
                "all_prices_available": True,
            }

        account = accounts_by_id[account_id]

        # LEFT JOIN returns a row with NULL holding columns for cash-only accounts.
        if symbol is None:
            continue

        price_is_available = current_price is not None and current_price > 0
        holding_value = shares * current_price if price_is_available else None

        if price_is_available:
            account["holdings_value"] += holding_value
        else:
            account["all_prices_available"] = False

        average_cost = total_cost / shares if shares else Decimal("0")

        account["holdings"].append({
            "symbol": symbol,
            "shares": shares,
            "total_cost": total_cost,
            "average_cost": average_cost,
            "current_price": current_price if price_is_available else None,
            "holding_value": holding_value,
            "currency_code": currency_code or "USD",
            "price_updated_at": price_updated_at,
        })

    accounts = list(accounts_by_id.values())

    for account in accounts:
        if account["all_prices_available"]:
            account["total_value"] = (
                account["cash_balance"] + account["holdings_value"]
            )
        else:
            # Do not present a partial holdings sum as the account's total value.
            account["total_value"] = None

    return render_template(
        "reports/account_summary.html",
        title="Account Summary",
        accounts=accounts,
        navigation=NAVIGATION,
    )


@bp.get("/holdings")
def holdings():
    return render_template(
        "module_placeholder.html",
        title="Holdings",
        description="A dedicated holdings report will be added in a later stage.",
        navigation=NAVIGATION,
    )
