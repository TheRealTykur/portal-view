from decimal import Decimal, InvalidOperation

from flask import flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.accounts import bp


BANK_ACCOUNTS_SQL = """
    SELECT id, account_name, account_last4, cash_balance
    FROM bank_accounts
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
