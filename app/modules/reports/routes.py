from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.reports import bp
from app.services.net_worth import calculate_current_net_worth


NEW_YORK = ZoneInfo('America/New_York')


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
        retirement_rows = connection.execute(
            """
            WITH latest AS (
                SELECT MAX(snapshot_date) AS snapshot_date
                FROM "401k_fund_snapshots"
            )
            SELECT h.contribution_type, SUM(h.quantity * f.price) AS market_value
            FROM "401k_fund_snapshots" AS f
            JOIN "401k_holdings" AS h
              ON h.snapshot_date = f.snapshot_date AND h.symbol = f.symbol
            JOIN latest ON latest.snapshot_date = f.snapshot_date
            GROUP BY h.contribution_type
            ORDER BY h.contribution_type;
            """
        ).fetchall()

    retirement_accounts = [
        {"id": index, "name": row[0], "cash_balance": row[1]}
        for index, row in enumerate(retirement_rows, start=1)
    ]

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
            "price_updated_at": (
                price_updated_at.astimezone(NEW_YORK)
                if price_updated_at is not None else None
            ),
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
        retirement_accounts=retirement_accounts,
        navigation=NAVIGATION,
    )


@bp.get("/net-worth")
def net_worth():
    """Display monthly net worth history and the latest calculated value."""
    today = datetime.now(NEW_YORK).date()
    current_year = today.year
    selected_year = request.args.get("year", "all").strip().lower()

    if selected_year != "all":
        try:
            selected_year = int(selected_year)
            if selected_year < 1900 or selected_year > current_year:
                raise ValueError
        except ValueError:
            selected_year = "all"

    with get_pool().connection() as connection:
        current = calculate_current_net_worth(connection)
        available_year_rows = connection.execute(
            """
            SELECT DISTINCT EXTRACT(YEAR FROM record_date)::INTEGER AS year
            FROM net_worth_history
            ORDER BY year DESC;
            """
        ).fetchall()

        if selected_year == "all":
            history_rows = connection.execute(
                """
                SELECT record_date, net_worth
                FROM net_worth_history
                WHERE record_date < %s
                ORDER BY record_date;
                """,
                (today,),
            ).fetchall()
        else:
            history_rows = connection.execute(
                """
                SELECT record_date, net_worth
                FROM net_worth_history
                WHERE EXTRACT(YEAR FROM record_date)::INTEGER = %s
                  AND record_date < %s
                ORDER BY record_date;
                """,
                (selected_year, today),
            ).fetchall()

    available_years = sorted(
        {int(row[0]) for row in available_year_rows if row[0] is not None}
        | {current_year},
        reverse=True,
    )

    chart_labels = [row[0].strftime("%b %d, %Y") for row in history_rows]
    chart_values = [float(row[1]) for row in history_rows]
    chart_is_current = [False] * len(history_rows)

    include_current_bar = selected_year == "all" or selected_year == current_year
    if include_current_bar and current["net_worth"] is not None:
        chart_labels.append(f"Current • {today.strftime('%b %d, %Y')}")
        chart_values.append(float(current["net_worth"]))
        chart_is_current.append(True)

    return render_template(
        "reports/net_worth.html",
        title="Net Worth",
        current=current,
        today=today,
        selected_year=selected_year,
        available_years=available_years,
        chart_labels=chart_labels,
        chart_values=chart_values,
        chart_is_current=chart_is_current,
        navigation=NAVIGATION,
    )


@bp.get("/holdings")
def holdings():
    """Keep old bookmarks working after Holdings is replaced by Net Worth."""
    return redirect(url_for("reports.net_worth"))
