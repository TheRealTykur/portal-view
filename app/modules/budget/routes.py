from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import psycopg
from flask import flash, redirect, render_template, request, url_for

from app.core.database import get_pool
from app.core.navigation import NAVIGATION
from app.modules.budget import bp

FREQUENCIES = ("Daily", "Weekly", "Bi-Weekly", "Monthly", "Yearly")
CATEGORY_TYPES = ("income", "expense")
CENT = Decimal("0.01")
DAYS = {
    "Daily": Decimal("1"),
    "Weekly": Decimal("7"),
    "Bi-Weekly": Decimal("14"),
    "Monthly": Decimal("365") / Decimal("12"),
    "Yearly": Decimal("365"),
}


def _money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _display_values(amount, frequency):
    daily = amount / DAYS[frequency]
    return {
        "daily": _money(daily),
        "weekly": _money(daily * 7),
        "biweekly": _money(daily * 14),
        "monthly": _money(daily * 365 / 12),
        "yearly": _money(daily * 365),
    }


def _form_values():
    name = (request.form.get("name") or "").strip()
    category_type = (request.form.get("category_type") or "").strip().lower()
    frequency = (request.form.get("frequency") or "").strip()
    raw_amount = (request.form.get("amount") or "").strip()
    if not name or len(name) > 100 or category_type not in CATEGORY_TYPES or frequency not in FREQUENCIES:
        raise ValueError
    amount = Decimal(raw_amount)
    if not amount.is_finite() or amount < 0 or amount >= Decimal("10000000000"):
        raise ValueError
    if _money(amount) != amount:
        raise ValueError
    return name, category_type, amount, frequency


@bp.get("/")
def index():
    with get_pool().connection() as connection:
        rows = connection.execute(
            """SELECT id, name, category_type, amount, frequency, sort_order, is_active
               FROM budget_categories ORDER BY sort_order, id;"""
        ).fetchall()
    categories = []
    totals = {key: Decimal("0.00") for key in ("daily", "weekly", "biweekly", "monthly", "yearly")}
    income_totals = totals.copy()
    expense_totals = totals.copy()
    for row in rows:
        category = dict(zip(("id", "name", "category_type", "amount", "frequency", "sort_order", "is_active"), row))
        category["values"] = _display_values(category["amount"], category["frequency"])
        if category["is_active"]:
            target = income_totals if category["category_type"] == "income" else expense_totals
            for key, value in category["values"].items():
                target[key] += value
        categories.append(category)
    for key in totals:
        totals[key] = income_totals[key] - expense_totals[key]
    return render_template("budget/index.html", categories=categories,
                           totals=totals, income_totals=income_totals,
                           expense_totals=expense_totals, frequencies=FREQUENCIES,
                           navigation=NAVIGATION)


@bp.post("/")
def create():
    try:
        name, category_type, amount, frequency = _form_values()
        with get_pool().connection() as connection:
            connection.execute(
                """INSERT INTO budget_categories (name, category_type, amount, frequency)
                   VALUES (%s, %s, %s, %s);""",
                (name, category_type, amount, frequency),
            )
    except (ValueError, InvalidOperation):
        flash("Enter a category, valid type, amount, and frequency. Amounts must be non-negative and limited to cents.", "danger")
    except psycopg.IntegrityError:
        flash("A category with that name already exists.", "warning")
    else:
        flash("Budget category added.", "success")
    return redirect(url_for("budget.index"))


@bp.post("/<int:category_id>/update")
def update(category_id):
    try:
        name, category_type, amount, frequency = _form_values()
        sort_order = int(request.form.get("sort_order", "0"))
        if sort_order < 0:
            raise ValueError
        with get_pool().connection() as connection:
            result = connection.execute(
                """UPDATE budget_categories SET name=%s, category_type=%s, amount=%s,
                   frequency=%s, sort_order=%s WHERE id=%s;""",
                (name, category_type, amount, frequency, sort_order, category_id),
            )
    except (ValueError, InvalidOperation):
        flash("Invalid category details. Check the amount, type, frequency, and display order.", "danger")
    except psycopg.IntegrityError:
        flash("A category with that name already exists.", "warning")
    else:
        flash("Budget category updated." if result.rowcount else "Category not found.", "success" if result.rowcount else "warning")
    return redirect(url_for("budget.index"))


@bp.post("/<int:category_id>/toggle")
def toggle(category_id):
    with get_pool().connection() as connection:
        result = connection.execute(
            "UPDATE budget_categories SET is_active = NOT is_active WHERE id=%s;", (category_id,)
        )
    flash("Category status updated." if result.rowcount else "Category not found.", "success" if result.rowcount else "warning")
    return redirect(url_for("budget.index"))
