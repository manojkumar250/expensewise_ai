from calendar import monthrange
from datetime import date, timedelta
import sqlite3
from statistics import median
from typing import Any, Dict, Optional, Protocol


FLEXIBLE_CATEGORIES = {
    "Shopping": "Review unplanned purchases and consider a 24-hour pause before buying.",
    "Entertainment": "Compare lower-cost activities and set a monthly entertainment limit.",
    "Food": "Planning meals and shopping with a list may help reduce food spending.",
    "Travel": "Combining errands or comparing routes may help lower travel costs.",
    "Bills": "Review recurring services and check whether your current plans still fit.",
    "Education": "Compare prices for planned materials and look for available discounts.",
    "Others": "Review uncategorized purchases and assign them a clear category next month.",
    "Healthcare": "Review bills for errors and check whether eligible benefits were applied; do not delay needed care to save money.",
}


class FinancialAssistant(Protocol):
    def analyze(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """Return explainable financial insights from a user's local data."""

    def answer(self, question: str, snapshot: Dict[str, Any]) -> str:
        """Answer a financial question using the supplied user snapshot."""


def _month_start(value, offset=0):
    month_index = value.year * 12 + value.month - 1 + offset
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def _month_end(value):
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


def _month_to_date_end(current_date, month_start):
    last_day = monthrange(month_start.year, month_start.month)[1]
    last_included_day = date(
        month_start.year, month_start.month, min(current_date.day, last_day)
    )
    return last_included_day + timedelta(days=1)


def build_financial_snapshot(
    database: sqlite3.Connection,
    user_id: int,
    current_date: Optional[date] = None,
) -> Dict[str, Any]:
    today = current_date or date.today()
    current_month = _month_start(today)
    next_month = _month_end(current_month)
    current_start = current_month.isoformat()
    current_end = next_month.isoformat()

    monthly_rows = database.execute(
        """
        SELECT type, category, COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE user_id = ? AND transaction_date >= ? AND transaction_date < ?
        GROUP BY type, category
        """,
        (user_id, current_start, current_end),
    ).fetchall()
    totals = {"income": 0.0, "expense": 0.0}
    expense_categories = {}
    income_categories = {}
    for row in monthly_rows:
        totals[row["type"]] += row["total"]
        if row["type"] == "expense":
            expense_categories[row["category"]] = row["total"]
        else:
            income_categories[row["category"]] = row["total"]

    previous_month = _month_start(today, -1)
    previous_end = _month_to_date_end(today, previous_month)
    comparison_start = previous_month.isoformat()
    comparison_end = previous_end.isoformat()
    previous_month_expenses = database.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        """,
        (user_id, comparison_start, comparison_end),
    ).fetchone()["total"]
    previous_category_rows = database.execute(
        """
        SELECT category, SUM(amount) AS total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        GROUP BY category
        """,
        (user_id, comparison_start, comparison_end),
    ).fetchall()
    previous_categories = {
        row["category"]: row["total"] for row in previous_category_rows
    }

    current_expense_rows = database.execute(
        """
        SELECT id, transaction_date, category, description, amount
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        ORDER BY transaction_date DESC, id DESC
        """,
        (user_id, current_start, current_end),
    ).fetchall()

    history_start = _month_start(today, -3).isoformat()
    history_rows = database.execute(
        """
        SELECT substr(transaction_date, 1, 7) AS month,
               SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END) AS expenses,
               COUNT(*) AS transaction_count
        FROM transactions
        WHERE user_id = ? AND transaction_date >= ? AND transaction_date < ?
        GROUP BY month
        ORDER BY month
        """,
        (user_id, history_start, current_start),
    ).fetchall()
    historical_months = [
        {
            "month": row["month"],
            "expenses": row["expenses"],
            "transaction_count": row["transaction_count"],
        }
        for row in history_rows
    ]

    anomaly_history = database.execute(
        """
        SELECT category, amount
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        """,
        (user_id, history_start, current_start),
    ).fetchall()
    amounts_by_category = {}
    for row in anomaly_history:
        amounts_by_category.setdefault(row["category"], []).append(row["amount"])

    budget_rows = database.execute(
        """
        SELECT b.category, b.amount,
               COALESCE(SUM(t.amount), 0) AS spent
        FROM budgets AS b
        LEFT JOIN transactions AS t
          ON t.user_id = b.user_id
         AND t.category = b.category
         AND t.type = 'expense'
         AND t.transaction_date >= ?
         AND t.transaction_date < ?
        WHERE b.user_id = ? AND b.month = ?
        GROUP BY b.category, b.amount
        ORDER BY b.category
        """,
        (current_start, current_end, user_id, current_month.strftime("%Y-%m")),
    ).fetchall()
    budgets = []
    for row in budget_rows:
        percentage = row["spent"] / row["amount"] * 100
        budgets.append(
            {
                "category": row["category"],
                "amount": row["amount"],
                "spent": row["spent"],
                "percentage": percentage,
                "status": (
                    "exceeded"
                    if percentage > 100
                    else "warning"
                    if percentage >= 80
                    else "safe"
                ),
            }
        )

    comparison_cutoff = _month_to_date_end(today, current_month).isoformat()
    comparison = {
        "current_month_to_date": database.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM transactions
            WHERE user_id = ? AND type = 'expense'
              AND transaction_date >= ? AND transaction_date < ?
            """,
            (user_id, current_start, comparison_cutoff),
        ).fetchone()["total"],
        "previous_month_to_date": previous_month_expenses,
    }

    income = totals["income"]
    expenses = totals["expense"]
    balance = income - expenses
    total_budget = sum(budget["amount"] for budget in budgets)
    current_month_to_date = comparison["current_month_to_date"]
    prior_month_to_date = comparison["previous_month_to_date"]
    category_changes = []
    current_category_to_date = database.execute(
        """
        SELECT category, SUM(amount) AS total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
          AND transaction_date >= ? AND transaction_date < ?
        GROUP BY category
        """,
        (user_id, current_start, comparison_cutoff),
    ).fetchall()
    for row in current_category_to_date:
        previous_amount = previous_categories.get(row["category"], 0)
        increase = row["total"] - previous_amount
        if increase > 0:
            category_changes.append(
                {
                    "category": row["category"],
                    "current": row["total"],
                    "previous": previous_amount,
                    "increase": increase,
                }
            )
    category_changes.sort(key=lambda item: item["increase"], reverse=True)

    return {
        "user_id": user_id,
        "month": current_month.strftime("%Y-%m"),
        "income": income,
        "expenses": expenses,
        "balance": balance,
        "savings_percentage": (balance / income * 100) if income > 0 else None,
        "expense_categories": expense_categories,
        "income_categories": income_categories,
        "top_category": max(
            expense_categories.items(), key=lambda item: item[1], default=None
        ),
        "comparison": comparison,
        "category_changes": category_changes,
        "historical_months": historical_months,
        "budgets": budgets,
        "total_budget": total_budget,
        "budget_utilization": (
            current_month_to_date / total_budget * 100 if total_budget else None
        ),
        "prediction": {
            "amount": (
                sum(item["expenses"] for item in historical_months)
                / len(historical_months)
                if len(historical_months) >= 2
                else None
            ),
            "months_used": len(historical_months),
            "status": "estimate" if len(historical_months) >= 2 else "insufficient_data",
        },
        "current_expenses": [dict(row) for row in current_expense_rows],
        "historical_amounts_by_category": amounts_by_category,
    }


class RuleBasedFinancialAssistant:
    """Local financial insights with deterministic, explainable calculations."""

    def analyze(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        income = snapshot["income"]
        expenses = snapshot["expenses"]
        balance = snapshot["balance"]
        current_to_date = snapshot["comparison"]["current_month_to_date"]
        previous_to_date = snapshot["comparison"]["previous_month_to_date"]

        if income > 0:
            savings_target = round(income * 0.05, 2)
            savings_target_text = (
                f"Based on ${income:.2f} in recorded income, a modest 5% "
                f"savings target is about ${savings_target:.2f}."
            )
        else:
            savings_target = None
            savings_target_text = (
                "Add income records to calculate a personalized savings target."
            )

        if balance < 0:
            health = "Recorded expenses are higher than recorded income this month."
        elif income > 0 and snapshot["savings_percentage"] >= 20:
            health = "Your recorded income currently exceeds expenses by a healthy margin."
        elif income > 0:
            health = "Your recorded income currently exceeds expenses."
        else:
            health = "There is not enough recorded income to assess this month's balance."

        trend = {
            "amount": current_to_date - previous_to_date,
            "direction": (
                "higher"
                if current_to_date > previous_to_date
                else "lower"
                if current_to_date < previous_to_date
                else "unchanged"
            ),
        }
        if previous_to_date > 0:
            trend["percentage"] = (trend["amount"] / previous_to_date) * 100
        else:
            trend["percentage"] = None

        insights = [health]
        if snapshot["top_category"]:
            category, amount = snapshot["top_category"]
            insights.append(
                f"{category} is your highest expense category this month at ${amount:.2f}."
            )
        if previous_to_date > 0:
            insights.append(
                f"Expenses recorded so far are {abs(trend['percentage']):.1f}% "
                f"{trend['direction']} than the same number of days last month."
            )
        elif current_to_date > 0:
            insights.append(
                "There is no recorded spending for the comparable period last month, "
                "so a percentage comparison is not available."
            )
        if snapshot["budget_utilization"] is not None:
            insights.append(
                f"Current-month budget utilization is "
                f"{snapshot['budget_utilization']:.1f}% based on recorded expenses."
            )

        suggestions = [savings_target_text]
        if snapshot["top_category"]:
            category, amount = snapshot["top_category"]
            tip = FLEXIBLE_CATEGORIES.get(category)
            if tip:
                suggestions.append(
                    f"{category} is currently your largest expense category "
                    f"(${amount:.2f} recorded). {tip}"
                )
        exceeded_budgets = [
            budget for budget in snapshot["budgets"] if budget["status"] == "exceeded"
        ]
        for budget in exceeded_budgets:
            suggestions.append(
                f"{budget['category']} is over its monthly budget. Review future "
                "optional spending in that category; the recorded transactions "
                "themselves are not assumed to be unnecessary."
            )
        if balance < 0:
            suggestions.append(
                "Expenses exceed recorded income. Review the largest flexible "
                "categories before setting a higher savings target."
            )

        anomalies = []
        for transaction in snapshot["current_expenses"]:
            historical_amounts = snapshot["historical_amounts_by_category"].get(
                transaction["category"], []
            )
            if len(historical_amounts) < 3:
                continue
            typical_amount = median(historical_amounts)
            threshold = max(typical_amount * 3, typical_amount + 50)
            if transaction["amount"] > threshold:
                anomalies.append(
                    {
                        "date": transaction["transaction_date"],
                        "category": transaction["category"],
                        "amount": transaction["amount"],
                        "description": transaction["description"],
                        "typical_amount": typical_amount,
                        "history_count": len(historical_amounts),
                        "reason": (
                            f"This is more than 3 times the prior 3-month median "
                            f"for {transaction['category']} "
                            f"(${typical_amount:.2f}, based on "
                            f"{len(historical_amounts)} transactions)."
                        ),
                    }
                )

        prediction = snapshot["prediction"]
        if prediction["amount"] is None:
            prediction_text = (
                "Expense prediction unavailable: record transactions in at least "
                "two previous months to build a simple estimate."
            )
        else:
            prediction_text = (
                f"Estimated upcoming monthly expenses: "
                f"${prediction['amount']:.2f}, based on average expenses from "
                f"{prediction['months_used']} recorded previous months. This is "
                "an estimate, not a guarantee."
            )

        return {
            "health": health,
            "trend": trend,
            "insights": insights,
            "suggestions": suggestions,
            "anomalies": anomalies,
            "prediction_text": prediction_text,
            "savings_target": savings_target,
        }

    def answer(self, question: str, snapshot: Dict[str, Any]) -> str:
        normalized = question.lower()
        analysis = self.analyze(snapshot)

        if any(word in normalized for word in ("predict", "estimate", "next month")):
            return analysis["prediction_text"]

        if any(word in normalized for word in ("unusual", "large transaction", "anomal")):
            if not analysis["anomalies"]:
                return (
                    "I did not find an expense that met the unusual-spending rule. "
                    "The check needs at least three prior same-category transactions "
                    "and flags amounts above three times their median (and at least "
                    "$50 above it). This does not determine whether a charge is valid."
                )
            anomaly = analysis["anomalies"][0]
            return (
                f"${anomaly['amount']:.2f} in {anomaly['category']} on "
                f"{anomaly['date']} was flagged. {anomaly['reason']} "
                "This is a statistical outlier, not a claim that the transaction "
                "is incorrect."
            )

        if any(word in normalized for word in ("budget", "within my limit")):
            if not snapshot["budgets"]:
                return "No budgets are recorded for this month yet."
            exceeded = [
                budget
                for budget in snapshot["budgets"]
                if budget["status"] == "exceeded"
            ]
            if exceeded:
                names = ", ".join(budget["category"] for budget in exceeded)
                return (
                    f"Recorded spending is above the allocated limit in: {names}. "
                    "Check each category budget for its current totals."
                )
            warning = [
                budget
                for budget in snapshot["budgets"]
                if budget["status"] == "warning"
            ]
            if warning:
                names = ", ".join(budget["category"] for budget in warning)
                return (
                    f"No category budget is over its limit, but these are at least "
                    f"80% used: {names}."
                )
            return "Your recorded spending is below the limits for your current budgets."

        if any(word in normalized for word in ("increased", "increase", "more than")):
            if not snapshot["category_changes"]:
                return (
                    "No category has higher recorded spending than the comparable "
                    "period last month."
                )
            change = snapshot["category_changes"][0]
            return (
                f"{change['category']} has the largest increase: "
                f"${change['current']:.2f} recorded so far versus "
                f"${change['previous']:.2f} in the same period last month "
                f"(a difference of ${change['increase']:.2f})."
            )

        if any(word in normalized for word in ("most", "highest", "spending the most")):
            if snapshot["top_category"] is None:
                return "No expenses are recorded for this month yet."
            category, amount = snapshot["top_category"]
            return (
                f"{category} is currently your highest expense category at "
                f"${amount:.2f} recorded this month."
            )

        if any(word in normalized for word in ("spent", "spend", "expense", "spending")):
            return (
                f"You have recorded ${snapshot['expenses']:.2f} in expenses "
                f"this month, with ${snapshot['comparison']['current_month_to_date']:.2f} "
                "recorded so far this month."
            )

        if any(word in normalized for word in ("save", "saving", "savings")):
            return " ".join(analysis["suggestions"][:2])

        if any(word in normalized for word in ("income", "balance", "financial health")):
            savings_rate = snapshot["savings_percentage"]
            if savings_rate is None:
                rate_text = "A savings percentage is unavailable without recorded income."
            else:
                rate_text = f"Your current savings percentage is {savings_rate:.1f}%."
            return (
                f"{analysis['health']} Income: ${snapshot['income']:.2f}; "
                f"expenses: ${snapshot['expenses']:.2f}; "
                f"balance: ${snapshot['balance']:.2f}. {rate_text}"
            )

        return (
            f"{analysis['health']} Ask about your highest spending category, "
            "monthly expenses, savings suggestions, budget status, spending "
            "changes, unusual expenses, or an upcoming-expense estimate."
        )
