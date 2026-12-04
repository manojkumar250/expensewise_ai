import csv
import io
from calendar import month_name
from datetime import date

from flask import (
    Blueprint,
    g,
    make_response,
    render_template,
    request,
    url_for,
)

from auth import login_required
from db import get_db
from report_filters import available_years, date_range, parse_filters
from transactions import TRANSACTION_CATEGORIES


reports_bp = Blueprint("reports", __name__, url_prefix="/reports")
ALL_CATEGORIES = (
    TRANSACTION_CATEGORIES["expense"] + TRANSACTION_CATEGORIES["income"]
)
MONTHS = [(month, month_name[month]) for month in range(1, 13)]


def _monthly_report(database, user_id, year, month, category):
    year_start, next_year_start = date_range(year)
    year_sql = """
        SELECT CAST(substr(transaction_date, 6, 2) AS INTEGER) AS month,
               type, SUM(amount) AS total
        FROM transactions
        WHERE user_id = ? AND transaction_date >= ? AND transaction_date < ?
    """
    year_parameters = [user_id, year_start, next_year_start]
    if category is not None:
        year_sql += " AND category = ?"
        year_parameters.append(category)
    year_sql += " GROUP BY month, type"
    yearly_rows = database.execute(year_sql, year_parameters).fetchall()

    monthly_totals = {
        month_number: {"income": 0.0, "expense": 0.0}
        for month_number in range(1, 13)
    }
    for row in yearly_rows:
        monthly_totals[row["month"]][row["type"]] = row["total"]

    selected_month_totals = monthly_totals[month]
    income = selected_month_totals["income"]
    expenses = selected_month_totals["expense"]
    balance = income - expenses
    monthly_summary = [
        {
            "month": month_number,
            "label": month_name[month_number],
            "income": totals["income"],
            "expenses": totals["expense"],
            "savings": totals["income"] - totals["expense"],
        }
        for month_number, totals in monthly_totals.items()
    ]

    month_start, next_month_start = date_range(year, month)
    category_sql = """
        SELECT category, SUM(amount) AS total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
    """
    category_parameters = [user_id, month_start, next_month_start]
    if category is not None:
        category_sql += " AND category = ?"
        category_parameters.append(category)
    category_sql += " GROUP BY category ORDER BY total DESC, category"
    category_rows = database.execute(category_sql, category_parameters).fetchall()

    transaction_sql = """
        SELECT id, transaction_date, type, category, description, amount,
               payment_method
        FROM transactions
        WHERE user_id = ? AND transaction_date >= ? AND transaction_date < ?
    """
    transaction_parameters = [user_id, month_start, next_month_start]
    if category is not None:
        transaction_sql += " AND category = ?"
        transaction_parameters.append(category)
    transaction_sql += " ORDER BY transaction_date DESC, id DESC"
    transactions = database.execute(
        transaction_sql, transaction_parameters
    ).fetchall()

    highest_spending_month = max(
        monthly_summary, key=lambda row: row["expenses"], default=None
    )
    if highest_spending_month and highest_spending_month["expenses"] == 0:
        highest_spending_month = None

    return {
        "income": income,
        "expenses": expenses,
        "savings": balance,
        "balance": balance,
        "most_expensive_category": category_rows[0] if category_rows else None,
        "highest_spending_month": highest_spending_month,
        "monthly_summary": monthly_summary,
        "category_rows": category_rows,
        "transactions": transactions,
        "annual_months": [row["label"] for row in monthly_summary],
        "annual_income": [row["income"] for row in monthly_summary],
        "annual_expenses": [row["expenses"] for row in monthly_summary],
        "annual_savings": [row["savings"] for row in monthly_summary],
    }


def _safe_csv_description(description):
    if description.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + description
    return description


def _get_report_filters():
    current_date = date.today()
    return parse_filters(
        request.args,
        ALL_CATEGORIES,
        default_month=current_date.month,
        default_year=current_date.year,
    )


@reports_bp.route("/")
@login_required
def index():
    filters = _get_report_filters()
    report = _monthly_report(
        get_db(),
        g.user["id"],
        filters["year"],
        filters["month"],
        filters["category"],
    )
    return render_template(
        "reports.html",
        report=report,
        filters=filters,
        categories=ALL_CATEGORIES,
        months=MONTHS,
        years=available_years(get_db(), g.user["id"]),
        chart_data={
            "months": report["annual_months"],
            "income": report["annual_income"],
            "expenses": report["annual_expenses"],
            "savings": report["annual_savings"],
            "categories": [row["category"] for row in report["category_rows"]],
            "categoryExpenses": [row["total"] for row in report["category_rows"]],
            "selectedMonth": month_name[filters["month"]],
            "selectedIncome": report["income"],
            "selectedExpenses": report["expenses"],
            "selectedSavings": report["savings"],
        },
        export_url=url_for(
            "reports.export_csv",
            year=filters["year"],
            month=filters["month"],
            category=filters["category"] or "all",
        ),
    )


@reports_bp.route("/export.csv")
@login_required
def export_csv():
    filters = _get_report_filters()
    month_start, next_month_start = date_range(filters["year"], filters["month"])
    sql = """
        SELECT transaction_date, type, category, description, amount,
               payment_method
        FROM transactions
        WHERE user_id = ? AND transaction_date >= ? AND transaction_date < ?
    """
    parameters = [g.user["id"], month_start, next_month_start]
    if filters["category"] is not None:
        sql += " AND category = ?"
        parameters.append(filters["category"])
    sql += " ORDER BY transaction_date, id"
    transactions = get_db().execute(sql, parameters).fetchall()

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        ["Date", "Type", "Category", "Description", "Amount", "Payment method"]
    )
    for transaction in transactions:
        writer.writerow(
            [
                transaction["transaction_date"],
                transaction["type"],
                transaction["category"],
                _safe_csv_description(transaction["description"]),
                f"{transaction['amount']:.2f}",
                transaction["payment_method"],
            ]
        )

    response = make_response(output.getvalue())
    response.mimetype = "text/csv"
    response.headers["Content-Disposition"] = (
        f"attachment; filename=expensewise-report-{filters['year']}-"
        f"{filters['month']:02d}.csv"
    )
    return response
