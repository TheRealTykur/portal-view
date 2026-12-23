from decimal import Decimal, InvalidOperation

from flask import flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.accounts import bp


BANK_ACCOUNTS_SQL = """
    SELECT id, account_name, account_last4, cash_balance
    FROM bank_accounts
    WHERE account_last4 <> '4010'
    ORDER BY account_name, id;
"""

UPDATE_BANK_ACCOUNT_SQL = """
    UPDATE bank_accounts
    SET cash_balance = %s,
        updated_at = NOW()
    WHERE id = %s;
"""


@bp.get("/")
def index():
    return render_template(
        "module_placeholder.html",
        title="Accounts",
        description="Brokerage account management will be added in a later development stage.",
        navigation=NAVIGATION,
    )


@bp.get("/bank")
def bank_accounts():
    """Display bank accounts with editable cash balances only."""
    with get_pool().connection() as connection:
        rows = connection.execute(BANK_ACCOUNTS_SQL).fetchall()

    return render_template(
        "accounts/bank_accounts.html",
        title="Bank Accounts",
        bank_accounts=rows,
        navigation=NAVIGATION,
    )


@bp.post("/bank/<int:account_id>/update")
def update_bank_account(account_id):
    """Update a bank account's cash balance without changing its identity."""
    cash_balance_text = request.form.get("cash_balance", "").strip()

    try:
        cash_balance = Decimal(cash_balance_text)
        if not cash_balance.is_finite():
            raise InvalidOperation
        rounded_balance = cash_balance.quantize(Decimal("0.01"))
        if rounded_balance != cash_balance or abs(rounded_balance) >= Decimal("10000000000000000"):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        flash("Enter a valid cash balance with no more than two decimal places.", "danger")
        return redirect(url_for("accounts.bank_accounts"))

    with get_pool().connection() as connection:
        result = connection.execute(
            UPDATE_BANK_ACCOUNT_SQL,
            (rounded_balance, account_id),
        )

    if result.rowcount == 0:
        flash("Bank account was not found.", "warning")
    else:
        flash("Cash balance updated.", "success")

    return redirect(url_for("accounts.bank_accounts"))


@bp.get("/401k")
def retirement_accounts():
    """Display the latest 401(k) holdings snapshot and available history."""
    selected_date_text = request.args.get("date", "latest").strip()
    with get_pool().connection() as connection:
        dates = connection.execute(
            """
            SELECT DISTINCT snapshot_date
            FROM "401k_fund_snapshots"
            ORDER BY snapshot_date DESC;
            """
        ).fetchall()
        available_dates = [row[0] for row in dates]
        latest_date = available_dates[0] if available_dates else None
        selected_date = latest_date
        if selected_date_text != "latest":
            try:
                from datetime import date
                requested_date = date.fromisoformat(selected_date_text)
                if requested_date in available_dates:
                    selected_date = requested_date
            except ValueError:
                pass
        rows = []
        if selected_date is not None:
            rows = connection.execute(
                """
                SELECT
                    f.symbol,
                    f.fund_name,
                    f.price,
                    COALESCE(SUM(h.quantity), 0) AS total_quantity,
                    COALESCE(SUM(h.quantity) FILTER (WHERE h.contribution_type = 'Employee Pre-tax'), 0),
                    COALESCE(SUM(h.quantity) FILTER (WHERE h.contribution_type = 'Safe Harbor Company Match'), 0),
                    COALESCE(SUM(h.quantity) FILTER (WHERE h.contribution_type = 'Employee Roth'), 0),
                    COALESCE(SUM(h.quantity * f.price), 0) AS market_value
                FROM "401k_fund_snapshots" AS f
                LEFT JOIN "401k_holdings" AS h
                  ON h.snapshot_date = f.snapshot_date AND h.symbol = f.symbol
                WHERE f.snapshot_date = %s
                GROUP BY f.snapshot_date, f.symbol, f.fund_name, f.price
                ORDER BY f.fund_name, f.symbol;
                """,
                (selected_date,),
            ).fetchall()

    holdings = [
        {
            "symbol": row[0], "fund_name": row[1], "price": row[2],
            "quantity": row[3], "pre_tax": row[4], "match": row[5],
            "roth": row[6], "market_value": row[7],
        }
        for row in rows
    ]
    total_value = sum((item["market_value"] for item in holdings), Decimal("0"))
    category_totals = {
        "pre_tax": sum((item["pre_tax"] * item["price"] for item in holdings), Decimal("0")),
        "match": sum((item["match"] * item["price"] for item in holdings), Decimal("0")),
        "roth": sum((item["roth"] * item["price"] for item in holdings), Decimal("0")),
    }
    return render_template(
        "accounts/401k_accounts.html",
        title="401(k) Holdings",
        holdings=holdings,
        available_dates=available_dates,
        selected_date=selected_date,
        total_value=total_value,
        category_totals=category_totals,
        navigation=NAVIGATION,
    )
