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


UPDATE_401K_ACCOUNT_SQL = """
    UPDATE "401k"
    SET cash_balance = %s,
        updated_at = NOW()
    WHERE id = %s;
"""


@bp.get("/401k")
def retirement_accounts():
    """Display 401(k) investment accounts with editable balances."""
    with get_pool().connection() as connection:
        rows = connection.execute(
            """
            SELECT id, account_name, cash_balance
            FROM "401k"
            ORDER BY account_name, id;
            """
        ).fetchall()

    retirement_accounts = [
        {"id": row[0], "name": row[1], "cash_balance": row[2]}
        for row in rows
    ]

    return render_template(
        "accounts/401k_accounts.html",
        title="401(k) Accounts",
        retirement_accounts=retirement_accounts,
        navigation=NAVIGATION,
    )


@bp.post("/401k/<int:account_id>/update")
def update_401k_account(account_id):
    """Update the balance of a 401(k) investment account."""
    cash_balance_text = request.form.get("cash_balance", "").strip()

    try:
        cash_balance = Decimal(cash_balance_text)
        if not cash_balance.is_finite() or cash_balance < 0:
            raise InvalidOperation
        rounded_balance = cash_balance.quantize(Decimal("0.01"))
        if rounded_balance != cash_balance or rounded_balance >= Decimal("10000000000000000"):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        flash("Enter a valid non-negative 401(k) balance with no more than two decimal places.", "danger")
        return redirect(url_for("accounts.retirement_accounts"))

    with get_pool().connection() as connection:
        result = connection.execute(
            UPDATE_401K_ACCOUNT_SQL,
            (rounded_balance, account_id),
        )

    if result.rowcount == 0:
        flash("401(k) account was not found.", "warning")
    else:
        flash("401(k) balance updated.", "success")

    return redirect(url_for("accounts.retirement_accounts"))
