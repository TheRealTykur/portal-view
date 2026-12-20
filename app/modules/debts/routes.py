from datetime import date
from decimal import Decimal, InvalidOperation

from flask import flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.debts import bp


DEBTS_SQL = """
    SELECT d.id, d.debt_name, d.account_number, d.payment_day,
           d.date_opened, d.maturity_date, d.original_loan_amount,
           d.term_months, d.interest_rate, d.payment_amount,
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

INSERT_DEBT_SQL = """
    INSERT INTO debts (
        debt_name, account_number, payment_day, date_opened, maturity_date,
        original_loan_amount, term_months, interest_rate, payment_amount
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING id;
"""


def _money_or_rate(raw, places, *, allow_zero=True):
    value = Decimal(raw)
    if not value.is_finite():
        raise InvalidOperation
    quantum = Decimal(1).scaleb(-places)
    normalized = value.quantize(quantum)
    if normalized != value or normalized < 0 or (not allow_zero and normalized == 0):
        raise InvalidOperation
    if abs(normalized) >= Decimal("10000000000000000"):
        raise InvalidOperation
    return normalized


@bp.get("/")
def index():
    with get_pool().connection() as connection:
        debts = connection.execute(DEBTS_SQL).fetchall()
    return render_template(
        "debts/index.html", title="Debts", debts=debts,
        today=date.today().isoformat(), navigation=NAVIGATION,
    )


@bp.post("/")
def create():
    name = request.form.get("debt_name", "").strip()
    account_number = request.form.get("account_number", "").strip()
    payment_day_text = request.form.get("payment_day", "").strip()
    opened_text = request.form.get("date_opened", "").strip()
    maturity_text = request.form.get("maturity_date", "").strip()
    amount_text = request.form.get("original_loan_amount", "").strip()
    term_text = request.form.get("term_months", "").strip()
    rate_text = request.form.get("interest_rate", "").strip()
    payment_text = request.form.get("payment_amount", "").strip()

    try:
        if not name or len(name) > 150:
            raise ValueError
        if not account_number or len(account_number) > 50:
            raise ValueError
        payment_day = int(payment_day_text)
        if payment_day < 1 or payment_day > 31:
            raise ValueError
        opened = date.fromisoformat(opened_text)
        maturity = date.fromisoformat(maturity_text)
        if maturity and maturity < opened:
            raise ValueError
        amount = _money_or_rate(amount_text, 2, allow_zero=False)
        term = int(term_text)
        if term <= 0 or term > 1200:
            raise ValueError
        rate = _money_or_rate(rate_text, 5)
        payment = _money_or_rate(payment_text, 2, allow_zero=False)
    except (InvalidOperation, ValueError, TypeError):
        flash("Check the debt name, account number, payment day (1–31), dates, original amount, term, interest rate, and payment amount.", "danger")
        return redirect(url_for("debts.index"))

    with get_pool().connection() as connection:
        connection.execute(INSERT_DEBT_SQL, (name, account_number, payment_day, opened, maturity, amount, term, rate, payment))
    flash(f"Debt '{name}' was added.", "success")
    return redirect(url_for("debts.index"))


@bp.post("/<int:debt_id>/update")
def update(debt_id):
    name = request.form.get("debt_name", "").strip()
    account_number = request.form.get("account_number", "").strip()
    payment_day_text = request.form.get("payment_day", "").strip()
    try:
        if not name or len(name) > 150 or not account_number or len(account_number) > 50:
            raise ValueError
        payment_day = int(payment_day_text)
        if not 1 <= payment_day <= 31:
            raise ValueError
        opened = date.fromisoformat(request.form.get("date_opened", "").strip())
        maturity = date.fromisoformat(request.form.get("maturity_date", "").strip())
        if maturity < opened:
            raise ValueError
        amount = _money_or_rate(request.form.get("original_loan_amount", "").strip(), 2, allow_zero=False)
        term = int(request.form.get("term_months", ""))
        if not 1 <= term <= 1200:
            raise ValueError
        rate = _money_or_rate(request.form.get("interest_rate", "").strip(), 5)
        payment = _money_or_rate(request.form.get("payment_amount", "").strip(), 2, allow_zero=False)
    except (InvalidOperation, ValueError, TypeError):
        flash("Check all debt details and ensure the payment day is between 1 and 31.", "danger")
        return redirect(url_for("debts.index"))

    with get_pool().connection() as connection:
        result = connection.execute(
            """UPDATE debts SET debt_name = %s, account_number = %s, payment_day = %s,
                      date_opened = %s, maturity_date = %s, original_loan_amount = %s,
                      term_months = %s, interest_rate = %s, payment_amount = %s
               WHERE id = %s RETURNING id""",
            (name, account_number, payment_day, opened, maturity, amount, term, rate, payment, debt_id),
        ).fetchone()
    if result:
        flash(f"Debt '{name}' was updated.", "success")
    else:
        flash("The selected debt was not found.", "warning")
    return redirect(url_for("debts.index"))
