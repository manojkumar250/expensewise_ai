from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import isfinite
import sqlite3

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from auth import login_required
from db import get_db
from transactions import TRANSACTION_CATEGORIES


budgets_bp = Blueprint("budgets", __name__, url_prefix="/budgets")
BUDGET_CATEGORIES = TRANSACTION_CATEGORIES["expense"]


def valid_month(month):
    try:
        return datetime.strptime(month, "%Y-%m").strftime("%Y-%m") == month
    except (TypeError, ValueError):
        return False


def calculate_monthly_budget_summary(database, user_id, month):
    if not valid_month(month):
        raise ValueError("Month must use the YYYY-MM format.")

    month_start = f"{month}-01"
    month_date = datetime.strptime(month, "%Y-%m")
    if month_date.month == 12:
        next_month_start = f"{month_date.year + 1}-01-01"
    else:
        next_month_start = f"{month_date.year}-{month_date.month + 1:02d}-01"

    budgets = database.execute(
        """
        SELECT b.id, b.category, b.amount,
               COALESCE(SUM(t.amount), 0) AS spent
        FROM budgets AS b
        LEFT JOIN transactions AS t
          ON t.user_id = b.user_id
         AND t.category = b.category
         AND t.type = 'expense'
         AND t.transaction_date >= ?
         AND t.transaction_date < ?
        WHERE b.user_id = ? AND b.month = ?
        GROUP BY b.id, b.category, b.amount
        ORDER BY b.category
        """,
        (month_start, next_month_start, user_id, month),
    ).fetchall()

    total_budget = sum(budget["amount"] for budget in budgets)
    total_spent = database.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        """,
        (user_id, month_start, next_month_start),
    ).fetchone()["total"]
    remaining = total_budget - total_spent
    utilization = (total_spent / total_budget * 100) if total_budget else 0

    category_budgets = []
    for budget in budgets:
        spent = budget["spent"]
        amount = budget["amount"]
        percentage = spent / amount * 100
        if percentage > 100:
            status = "exceeded"
        elif percentage >= 80:
            status = "warning"
        else:
            status = "safe"
        category_budgets.append(
            {
                "id": budget["id"],
                "category": budget["category"],
                "amount": amount,
                "spent": spent,
                "remaining": amount - spent,
                "percentage": percentage,
                "progress": min(percentage, 100),
                "status": status,
            }
        )

    return {
        "month": month,
        "total_budget": total_budget,
        "total_spent": total_spent,
        "remaining": remaining,
        "utilization": utilization,
        "category_budgets": category_budgets,
    }


def _validate_budget(form):
    category = form.get("category", "").strip()
    amount_text = form.get("amount", "").strip()
    month = form.get("month", "").strip()

    if category not in BUDGET_CATEGORIES:
        return None, "Choose a valid expense category."
    try:
        amount = Decimal(amount_text)
    except (InvalidOperation, ValueError):
        return None, "Enter a valid budget amount."

    if not amount.is_finite() or amount <= 0:
        return None, "Budget amount must be greater than zero."
    if amount.as_tuple().exponent < -2:
        return None, "Budget amount can have no more than two decimal places."
    try:
        numeric_amount = float(amount)
    except OverflowError:
        return None, "Enter a smaller budget amount."
    if not isfinite(numeric_amount):
        return None, "Enter a smaller budget amount."
    if not valid_month(month):
        return None, "Choose a valid month in YYYY-MM format."

    return {
        "category": category,
        "amount": numeric_amount,
        "month": month,
    }, None


def _get_owned_budget(budget_id):
    budget = get_db().execute(
        """
        SELECT id, user_id, category, amount, month
        FROM budgets
        WHERE id = ? AND user_id = ?
        """,
        (budget_id, g.user["id"]),
    ).fetchone()
    if budget is None:
        abort(404)
    return budget


def _render_budget_form(budget=None, form_data=None, error=None):
    values = dict(budget) if budget is not None else {
        "category": "",
        "amount": "",
        "month": date.today().strftime("%Y-%m"),
    }
    if form_data is not None:
        values.update(form_data)
    return render_template(
        "budget_form.html",
        budget=budget,
        values=values,
        categories=BUDGET_CATEGORIES,
        error=error,
    )


def _selected_month():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    if not valid_month(month):
        abort(400, description="Month must use the YYYY-MM format.")
    return month


@budgets_bp.route("/")
@login_required
def list_budgets():
    month = _selected_month()
    summary = calculate_monthly_budget_summary(get_db(), g.user["id"], month)
    budgets = get_db().execute(
        """
        SELECT id, category, amount, month
        FROM budgets
        WHERE user_id = ?
        ORDER BY month DESC, category
        """,
        (g.user["id"],),
    ).fetchall()
    return render_template(
        "budgets.html",
        summary=summary,
        budgets=budgets,
        categories=BUDGET_CATEGORIES,
        selected_month=month,
    )


@budgets_bp.route("/new", methods=("GET", "POST"))
@login_required
def create_budget():
    if request.method == "POST":
        budget, error = _validate_budget(request.form)
        if error is not None:
            return _render_budget_form(form_data=request.form, error=error), 400

        database = get_db()
        try:
            database.execute(
                """
                INSERT INTO budgets (user_id, category, amount, month)
                VALUES (?, ?, ?, ?)
                """,
                (g.user["id"], budget["category"], budget["amount"], budget["month"]),
            )
            database.commit()
        except sqlite3.IntegrityError:
            database.rollback()
            return _render_budget_form(
                form_data=request.form,
                error="A budget already exists for this category and month.",
            ), 400

        flash("Budget created.", "success")
        return redirect(url_for("budgets.list_budgets", month=budget["month"]))

    return _render_budget_form()


@budgets_bp.route("/<int:budget_id>/edit", methods=("GET", "POST"))
@login_required
def edit_budget(budget_id):
    budget = _get_owned_budget(budget_id)
    if request.method == "POST":
        updated, error = _validate_budget(request.form)
        if error is not None:
            return _render_budget_form(
                budget=budget, form_data=request.form, error=error
            ), 400

        database = get_db()
        try:
            database.execute(
                """
                UPDATE budgets
                SET category = ?, amount = ?, month = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    updated["category"],
                    updated["amount"],
                    updated["month"],
                    budget_id,
                    g.user["id"],
                ),
            )
            database.commit()
        except sqlite3.IntegrityError:
            database.rollback()
            return _render_budget_form(
                budget=budget,
                form_data=request.form,
                error="A budget already exists for this category and month.",
            ), 400

        flash("Budget updated.", "success")
        return redirect(url_for("budgets.list_budgets", month=updated["month"]))

    return _render_budget_form(budget=budget)


@budgets_bp.route("/<int:budget_id>/delete", methods=("POST",))
@login_required
def delete_budget(budget_id):
    budget = _get_owned_budget(budget_id)
    database = get_db()
    database.execute(
        "DELETE FROM budgets WHERE id = ? AND user_id = ?",
        (budget_id, g.user["id"]),
    )
    database.commit()
    flash("Budget deleted.", "success")
    return redirect(url_for("budgets.list_budgets", month=budget["month"]))
