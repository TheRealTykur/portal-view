from datetime import date
from decimal import Decimal, InvalidOperation

from flask import current_app, flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.debt_payments import bp


DEBTS_SQL = """
    SELECT d.id, d.debt_name, d.account_number, d.payment_day, d.original_loan_amount,
           COALESCE(p.loan_balance, d.original_loan_amount) AS current_balance,
           p.payment_date AS last_payment_date
    FROM debts AS d
    LEFT JOIN LATERAL (
        SELECT dp.loan_balance, dp.payment_date
        FROM debt_payments AS dp
        WHERE dp.debt_id = d.id
        ORDER BY dp.payment_date DESC, dp.created_at DESC, dp.id DESC
        LIMIT 1
    ) AS p ON TRUE
    ORDER BY d.debt_name, d.id;
"""

RECENT_PAYMENTS_SQL = """
    SELECT dp.id, d.debt_name, d.account_number, dp.payment_date, dp.principal,
           dp.interest, dp.loan_balance
    FROM debt_payments AS dp
    JOIN debts AS d ON d.id = dp.debt_id
    ORDER BY dp.payment_date DESC, dp.created_at DESC, dp.id DESC
    LIMIT 100;
"""

LOCK_DEBT_SQL = "SELECT id, original_loan_amount FROM debts WHERE id = %s FOR UPDATE;"
LATEST_PAYMENT_SQL = """
    SELECT payment_date, loan_balance
    FROM debt_payments
    WHERE debt_id = %s
    ORDER BY payment_date DESC, created_at DESC, id DESC
    LIMIT 1;
"""
INSERT_PAYMENT_SQL = """
    INSERT INTO debt_payments (debt_id, payment_date, principal, interest, loan_balance)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING id;
"""


def _parse_amount(raw):
    value = Decimal(raw)
    if not value.is_finite():
        raise InvalidOperation
    normalized = value.quantize(Decimal("0.01"))
    if normalized != value or normalized < 0 or normalized >= Decimal("10000000000000000"):
        raise InvalidOperation
    return normalized


@bp.get("/")
def index():
    with get_pool().connection() as connection:
        debts = connection.execute(DEBTS_SQL).fetchall()
        recent_payments = connection.execute(RECENT_PAYMENTS_SQL).fetchall()
    return render_template(
        "debt_payments/index.html", title="Debt Payments", debts=debts,
        recent_payments=recent_payments, today=date.today().isoformat(),
        navigation=NAVIGATION,
    )


@bp.post("/")
def create():
    try:
        debt_id = int(request.form.get("debt_id", ""))
        if debt_id <= 0:
            raise ValueError
        payment_date = date.fromisoformat(request.form.get("payment_date", "").strip())
        principal = _parse_amount(request.form.get("principal", "").strip())
        interest = _parse_amount(request.form.get("interest", "").strip())
        if principal + interest <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        flash("Enter a valid debt, payment date, principal, and interest amount.", "danger")
        return redirect(url_for("debt_payments.index"))

    try:
        with get_pool().connection() as connection:
            with connection.transaction():
                debt = connection.execute(LOCK_DEBT_SQL, (debt_id,)).fetchone()
                if debt is None:
                    raise ValueError("The selected debt was not found.")

                latest = connection.execute(LATEST_PAYMENT_SQL, (debt_id,)).fetchone()
                previous_balance = latest[1] if latest else debt[1]
                if latest and payment_date < latest[0]:
                    raise ValueError("Payment date cannot be earlier than the most recently recorded payment.")
                if principal > previous_balance:
                    raise ValueError("Principal paid cannot exceed the remaining loan balance.")

                new_balance = (previous_balance - principal).quantize(Decimal("0.01"))
                connection.execute(
                    INSERT_PAYMENT_SQL,
                    (debt_id, payment_date, principal, interest, new_balance),
                )

        flash(f"Debt payment recorded. Remaining principal: ${new_balance:,.2f}.", "success")
    except ValueError as exc:
        flash(str(exc), "warning")
    except Exception:
        current_app.logger.exception("Unable to save debt payment")
        flash("The payment could not be saved. No payment was recorded.", "danger")

    return redirect(url_for("debt_payments.index"))
