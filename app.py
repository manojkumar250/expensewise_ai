import os
from datetime import date

import click
from flask import Flask, g, redirect, render_template, url_for

from auth import auth_bp, init_auth, login_required
from assistant import assistant_bp
from budgets import budgets_bp, calculate_monthly_budget_summary
from config import Config
from db import init_app as init_db_app
from db import init_db
from db import get_db
from reports import reports_bp
from services.ai_insights import RuleBasedFinancialAssistant, build_financial_snapshot
from transactions import transactions_bp


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    if test_config is not None:
        app.config.update(test_config)

    if app.config["DATABASE"] is None:
        app.config["DATABASE"] = os.path.join(app.instance_path, "expensewise.sqlite3")

    os.makedirs(app.instance_path, exist_ok=True)
    init_db_app(app)
    init_auth(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(assistant_bp)
    financial_assistant = RuleBasedFinancialAssistant()

    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        database = get_db()
        totals = {
            row["type"]: row["total"]
            for row in database.execute(
                """
                SELECT type, COALESCE(SUM(amount), 0) AS total
                FROM transactions
                WHERE user_id = ?
                GROUP BY type
                """,
                (g.user["id"],),
            )
        }
        income = totals.get("income", 0)
        expenses = totals.get("expense", 0)
        balance = income - expenses
        recent_transactions = database.execute(
            """
            SELECT id, type, amount, category, description, transaction_date
            FROM transactions
            WHERE user_id = ?
            ORDER BY transaction_date DESC, id DESC
            LIMIT 5
            """,
            (g.user["id"],),
        ).fetchall()
        current_month = date.today().strftime("%Y-%m")
        budget_summary = calculate_monthly_budget_summary(
            database, g.user["id"], current_month
        )
        financial_snapshot = build_financial_snapshot(database, g.user["id"])
        financial_analysis = financial_assistant.analyze(financial_snapshot)
        return render_template(
            "dashboard.html",
            total_income=income,
            total_expenses=expenses,
            balance=balance,
            total_savings=balance,
            recent_transactions=recent_transactions,
            budget_summary=budget_summary,
            financial_snapshot=financial_snapshot,
            financial_analysis=financial_analysis,
        )

    @app.cli.command("init-db")
    def init_db_command():
        """Create the application's database tables."""
        init_db()
        click.echo("Database initialized.")

    return app


app = create_app()
