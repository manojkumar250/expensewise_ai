from datetime import date
from decimal import Decimal, InvalidOperation
from math import isfinite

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
from report_filters import available_years, parse_filters, transaction_conditions


transactions_bp = Blueprint("transactions", __name__, url_prefix="/transactions")

TRANSACTION_CATEGORIES = {
    "expense": [
        "Food",
        "Shopping",
        "Travel",
        "Education",
        "Bills",
        "Healthcare",
        "Entertainment",
        "Others",
    ],
    "income": [
        "Salary",
        "Freelancing",
        "Business",
        "Investments",
        "Other income",
    ],
}
PAYMENT_METHODS = [
    "Cash",
    "Debit/Credit card",
    "Bank transfer",
    "Digital wallet",
    "Other",
]
TRANSACTION_TYPES = ("income", "expense")


def _validate_transaction(form):
    transaction_type = form.get("type", "").strip()
    amount_text = form.get("amount", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    transaction_date = form.get("transaction_date", "").strip()
    payment_method = form.get("payment_method", "").strip()

    if transaction_type not in TRANSACTION_TYPES:
        return None, "Choose income or expense as the transaction type."

    try:
        amount = Decimal(amount_text)
    except (InvalidOperation, ValueError):
        return None, "Enter a valid amount."

    if not amount.is_finite() or amount <= 0:
        return None, "Amount must be greater than zero."
    if amount.as_tuple().exponent < -2:
        return None, "Amount can have no more than two decimal places."
    try:
        numeric_amount = float(amount)
    except OverflowError:
        return None, "Enter a smaller amount."
    if not isfinite(numeric_amount):
        return None, "Enter a smaller amount."
    if category not in TRANSACTION_CATEGORIES[transaction_type]:
        return None, "Choose a valid category for this transaction type."
    if len(description) > 500:
        return None, "Description must be 500 characters or fewer."
    try:
        parsed_date = date.fromisoformat(transaction_date)
    except ValueError:
        return None, "Enter a valid transaction date."
    if parsed_date.isoformat() != transaction_date:
        return None, "Enter a valid transaction date."
    if payment_method not in PAYMENT_METHODS:
        return None, "Choose a valid payment method."

    return {
        "type": transaction_type,
        "amount": numeric_amount,
        "category": category,
        "description": description,
        "transaction_date": transaction_date,
        "payment_method": payment_method,
    }, None


def _get_owned_transaction(transaction_id):
    transaction = get_db().execute(
        """
        SELECT id, user_id, type, amount, category, description,
               transaction_date, payment_method
        FROM transactions
        WHERE id = ? AND user_id = ?
        """,
        (transaction_id, g.user["id"]),
    ).fetchone()
    if transaction is None:
        abort(404)
    return transaction


def _render_form(transaction=None, form_data=None, error=None):
    values = dict(transaction) if transaction is not None else {
        "type": "expense",
        "amount": "",
        "category": "",
        "description": "",
        "transaction_date": date.today().isoformat(),
        "payment_method": "Other",
    }
    if form_data is not None:
        values.update(form_data)
    return render_template(
        "transaction_form.html",
        transaction=transaction,
        values=values,
        transaction_categories=TRANSACTION_CATEGORIES,
        payment_methods=PAYMENT_METHODS,
        error=error,
    )


@transactions_bp.route("/")
@login_required
def list_transactions():
    filters = parse_filters(request.args, TRANSACTION_CATEGORIES["expense"] + TRANSACTION_CATEGORIES["income"])
    where_clause, parameters = transaction_conditions(g.user["id"], filters)
    rows = get_db().execute(
        f"""
        SELECT id, type, amount, category, description, transaction_date,
               payment_method
        FROM transactions
        WHERE {where_clause}
        ORDER BY transaction_date DESC, id DESC
        """,
        parameters,
    ).fetchall()
    return render_template(
        "transactions.html",
        transactions=rows,
        filters=filters,
        categories=TRANSACTION_CATEGORIES["expense"] + TRANSACTION_CATEGORIES["income"],
        years=available_years(get_db(), g.user["id"]),
    )


@transactions_bp.route("/new", methods=("GET", "POST"))
@login_required
def create_transaction():
    if request.method == "POST":
        transaction, error = _validate_transaction(request.form)
        if error is not None:
            return _render_form(form_data=request.form, error=error), 400

        database = get_db()
        database.execute(
            """
            INSERT INTO transactions
                (user_id, type, amount, category, description,
                 transaction_date, payment_method)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["id"],
                transaction["type"],
                transaction["amount"],
                transaction["category"],
                transaction["description"],
                transaction["transaction_date"],
                transaction["payment_method"],
            ),
        )
        database.commit()
        flash("Transaction added.", "success")
        return redirect(url_for("transactions.list_transactions"))

    return _render_form()


@transactions_bp.route("/<int:transaction_id>/edit", methods=("GET", "POST"))
@login_required
def edit_transaction(transaction_id):
    transaction = _get_owned_transaction(transaction_id)
    if request.method == "POST":
        updated, error = _validate_transaction(request.form)
        if error is not None:
            return _render_form(
                transaction=transaction,
                form_data=request.form,
                error=error,
            ), 400

        database = get_db()
        database.execute(
            """
            UPDATE transactions
            SET type = ?, amount = ?, category = ?, description = ?,
                transaction_date = ?, payment_method = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                updated["type"],
                updated["amount"],
                updated["category"],
                updated["description"],
                updated["transaction_date"],
                updated["payment_method"],
                transaction_id,
                g.user["id"],
            ),
        )
        database.commit()
        flash("Transaction updated.", "success")
        return redirect(url_for("transactions.list_transactions"))

    return _render_form(transaction=transaction)


@transactions_bp.route("/<int:transaction_id>/delete", methods=("POST",))
@login_required
def delete_transaction(transaction_id):
    _get_owned_transaction(transaction_id)
    database = get_db()
    database.execute(
        "DELETE FROM transactions WHERE id = ? AND user_id = ?",
        (transaction_id, g.user["id"]),
    )
    database.commit()
    flash("Transaction deleted.", "success")
    return redirect(url_for("transactions.list_transactions"))
