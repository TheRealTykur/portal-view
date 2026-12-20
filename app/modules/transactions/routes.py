import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from flask import current_app, flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.transactions import bp


ACCOUNTS_SQL = """
    SELECT id, name, cash_balance
    FROM accounts
    ORDER BY name, id;
"""

RECENT_TRANSACTIONS_SQL = """
    SELECT
        t.id,
        a.name,
        t.symbol,
        t.quantity,
        t.price,
        (t.quantity * t.price) AS transaction_total,
        t.trade_date
    FROM transactions AS t
    JOIN accounts AS a ON a.id = t.account_id
    ORDER BY t.trade_date DESC, t.created_at DESC, t.id DESC
    LIMIT 50;
"""

DEDUCT_CASH_SQL = """
    UPDATE accounts
    SET cash_balance = cash_balance - %s
    WHERE id = %s
      AND cash_balance >= %s
    RETURNING id;
"""

ACCOUNT_EXISTS_SQL = "SELECT id FROM accounts WHERE id = %s;"

INSERT_TRANSACTION_SQL = """
    INSERT INTO transactions (account_id, symbol, quantity, price, trade_date)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING id;
"""

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9.^=-]{0,19}$")
FOUR_DECIMAL_PLACES = Decimal("0.0001")
TWO_DECIMAL_PLACES = Decimal("0.01")
NUMERIC_18_4_LIMIT = Decimal("100000000000000")
NUMERIC_18_2_LIMIT = Decimal("10000000000000000")


def _parse_numeric_18_4(raw_value, *, allow_zero):
    """Parse a PostgreSQL NUMERIC(18,4) value without silent rounding."""
    value = Decimal(raw_value)
    if not value.is_finite():
        raise InvalidOperation

    normalized = value.quantize(FOUR_DECIMAL_PLACES)
    if normalized != value or abs(normalized) >= NUMERIC_18_4_LIMIT:
        raise InvalidOperation
    if normalized < 0 or (not allow_zero and normalized == 0):
        raise InvalidOperation
    return normalized


def _redirect_with_message(message, category="danger"):
    flash(message, category)
    return redirect(url_for("transactions.index"))


@bp.get("/")
def index():
    """Show the purchase form and the latest 50 recorded transactions."""
    with get_pool().connection() as connection:
        accounts = connection.execute(ACCOUNTS_SQL).fetchall()
        recent_transactions = connection.execute(RECENT_TRANSACTIONS_SQL).fetchall()

    return render_template(
        "transactions/index.html",
        title="Transactions",
        accounts=accounts,
        recent_transactions=recent_transactions,
        today=date.today().isoformat(),
        navigation=NAVIGATION,
    )


@bp.post("/")
def create():
    """Record a buy and deduct its cash cost in one database transaction."""
    account_id_text = request.form.get("account_id", "").strip()
    symbol = request.form.get("symbol", "").strip().upper()
    quantity_text = request.form.get("quantity", "").strip()
    price_text = request.form.get("price", "").strip()
    trade_date_text = request.form.get("trade_date", "").strip()

    try:
        account_id = int(account_id_text)
        if account_id <= 0:
            raise ValueError
        quantity = _parse_numeric_18_4(quantity_text, allow_zero=False)
        price = _parse_numeric_18_4(price_text, allow_zero=True)
        trade_date = date.fromisoformat(trade_date_text)
        if not SYMBOL_PATTERN.fullmatch(symbol):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return _redirect_with_message(
            "Check the account, ticker, quantity, price, and trade date. "
            "Quantity must be positive, price cannot be negative, and numeric "
            "values support up to four decimal places."
        )

    # accounts.cash_balance is NUMERIC(18,2), while transaction quantity and
    # price are NUMERIC(18,4). Round only the cash debit to cents.
    try:
        with localcontext() as decimal_context:
            decimal_context.prec = 50
            purchase_total = (quantity * price).quantize(
                TWO_DECIMAL_PLACES,
                rounding=ROUND_HALF_UP,
            )
    except InvalidOperation:
        return _redirect_with_message("The purchase total is outside the supported range.")

    if purchase_total >= NUMERIC_18_2_LIMIT:
        return _redirect_with_message("The purchase total exceeds the supported cash balance range.")

    try:
        with get_pool().connection() as connection:
            with connection.transaction():
                debit_result = connection.execute(
                    DEDUCT_CASH_SQL,
                    (purchase_total, account_id, purchase_total),
                )

                if debit_result.fetchone() is None:
                    account_result = connection.execute(ACCOUNT_EXISTS_SQL, (account_id,))
                    account_exists = account_result.fetchone() is not None
                    failure_message = (
                        "The account does not have enough available cash for this purchase. "
                        "No transaction was saved."
                        if account_exists
                        else "The selected account was not found. No transaction was saved."
                    )
                else:
                    connection.execute(
                        INSERT_TRANSACTION_SQL,
                        (account_id, symbol, quantity, price, trade_date),
                    )
                    failure_message = None

        if failure_message:
            return _redirect_with_message(failure_message, "warning")

        return _redirect_with_message(
            f"Purchase recorded: {quantity} {symbol} at ${price} per share. "
            f"${purchase_total} deducted from account cash.",
            "success",
        )
    except Exception:
        current_app.logger.exception("Unable to save investment transaction")
        return _redirect_with_message(
            "The transaction could not be saved. The account cash balance was not changed."
        )
