from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from flask import flash, redirect, render_template, request, url_for
import psycopg

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.utilities import bp


NEW_YORK = ZoneInfo("America/New_York")
MONTHS = [
    (1, "January"), (2, "February"), (3, "March"), (4, "April"),
    (5, "May"), (6, "June"), (7, "July"), (8, "August"),
    (9, "September"), (10, "October"), (11, "November"), (12, "December"),
]
UTILITY_FIELDS = ("water", "electric", "gas", "internet", "sewer")


def _parse_amount(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    value = Decimal(raw)
    if (
        not value.is_finite()
        or value < 0
        or value.quantize(Decimal("0.01")) != value
    ):
        raise InvalidOperation
    if value >= Decimal("10000000000000000"):
        raise InvalidOperation
    return value


def _read_amounts(form):
    values = [_parse_amount(form.get(field)) for field in UTILITY_FIELDS]
    if all(value is None for value in values):
        raise ValueError("Enter at least one utility amount.")
    return values


@bp.get("/")
def index():
    # Use the app's Eastern calendar year for the add form.
    current = datetime.now(NEW_YORK).date()

    with get_pool().connection() as connection:
        rows = connection.execute(
            """
            SELECT id, bill_month, water, electric, gas, internet, sewer,
                   COALESCE(water, 0) + COALESCE(electric, 0) +
                   COALESCE(gas, 0) + COALESCE(internet, 0) +
                   COALESCE(sewer, 0) AS monthly_total,
                   (water IS NOT NULL AND electric IS NOT NULL AND gas IS NOT NULL
                    AND internet IS NOT NULL AND sewer IS NOT NULL) AS is_complete
            FROM utilities_bills
            ORDER BY bill_month DESC;
            """
        ).fetchall()

    return render_template(
        "utilities/index.html",
        title="Utilities",
        rows=rows,
        months=MONTHS,
        current_year=current.year,
        current_month=current.month,
        navigation=NAVIGATION,
    )


@bp.post("/")
def create():
    try:
        month = int(request.form.get("month", ""))
        if not 1 <= month <= 12:
            raise ValueError
        amounts = _read_amounts(request.form)
    except (InvalidOperation, ValueError, TypeError):
        flash(
            "Choose a valid month and enter at least one non-negative utility amount "
            "with no more than two decimal places.",
            "danger",
        )
        return redirect(url_for("utilities.index"))

    current_year = datetime.now(NEW_YORK).year
    bill_month = date(current_year, month, 1)

    try:
        with get_pool().connection() as connection:
            connection.execute(
                """INSERT INTO utilities_bills
                   (bill_month, water, electric, gas, internet, sewer)
                   VALUES (%s, %s, %s, %s, %s, %s);""",
                (bill_month, *amounts),
            )
    except psycopg.IntegrityError:
        flash(f"A utility entry for {bill_month.strftime('%B %Y')} already exists. Edit the existing row instead.", "warning")
        return redirect(url_for("utilities.index"))

    flash(f"{bill_month.strftime('%B %Y')} utility bills were added.", "success")
    return redirect(url_for("utilities.index"))


@bp.post("/<int:bill_id>/update")
def update(bill_id):
    try:
        month = int(request.form.get("month", ""))
        if not 1 <= month <= 12:
            raise ValueError
        amounts = _read_amounts(request.form)
    except (InvalidOperation, ValueError, TypeError):
        flash(
            "Choose a valid month and enter at least one non-negative utility amount "
            "with no more than two decimal places.",
            "danger",
        )
        return redirect(url_for("utilities.index"))

    try:
        with get_pool().connection() as connection:
            result = connection.execute(
                """UPDATE utilities_bills
                   SET bill_month = make_date(EXTRACT(YEAR FROM bill_month)::integer, %s, 1),
                       water = %s, electric = %s, gas = %s, internet = %s, sewer = %s
                   WHERE id = %s
                   RETURNING bill_month;""",
                (month, *amounts, bill_id),
            ).fetchone()
    except psycopg.IntegrityError:
        flash("That month already has an entry. Choose another month or edit the existing entry.", "warning")
        return redirect(url_for("utilities.index"))

    if result:
        flash(f"{result[0].strftime('%B %Y')} utility bills were updated.", "success")
    else:
        flash("The selected utility entry was not found.", "warning")
    return redirect(url_for("utilities.index"))
