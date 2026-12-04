from datetime import date

from flask import abort


def parse_filters(args, categories, default_month=None, default_year=None):
    month_value = args.get("month", "")
    year_value = args.get("year", "")
    category_value = args.get("category", "")

    month = default_month if month_value == "" else _parse_integer(month_value)
    year = default_year if year_value == "" else _parse_integer(year_value)
    category = None if category_value in ("", "all") else category_value

    if month is not None and not 1 <= month <= 12:
        abort(400, description="Month must be between 1 and 12.")
    if year is not None and not 1 <= year <= 9998:
        abort(400, description="Year must be between 1 and 9998.")
    if category is not None and category not in categories:
        abort(400, description="Choose a valid transaction category.")

    return {
        "month": month,
        "year": year,
        "category": category,
    }


def _parse_integer(value):
    try:
        if not value.isdecimal():
            raise ValueError
        return int(value)
    except (AttributeError, ValueError):
        abort(400, description="Month and year filters must be whole numbers.")


def date_range(year, month=None):
    if year is None:
        return None
    start = date(year, month or 1, 1)
    if month is None:
        next_start = date(year + 1, 1, 1)
    elif month == 12:
        next_start = date(year + 1, 1, 1)
    else:
        next_start = date(year, month + 1, 1)
    return start.isoformat(), next_start.isoformat()


def available_years(database, user_id):
    current_year = date.today().year
    result = {
        row["year"]
        for row in database.execute(
            """
            SELECT DISTINCT CAST(substr(transaction_date, 1, 4) AS INTEGER) AS year
            FROM transactions
            WHERE user_id = ?
            """,
            (user_id,),
        )
    }
    return sorted(result.union({current_year}), reverse=True)


def transaction_conditions(user_id, filters):
    clauses = ["user_id = ?"]
    parameters = [user_id]

    if filters["year"] is not None:
        bounds = date_range(filters["year"], filters["month"])
        clauses.append("transaction_date >= ? AND transaction_date < ?")
        parameters.extend(bounds)
    elif filters["month"] is not None:
        clauses.append("substr(transaction_date, 6, 2) = ?")
        parameters.append(f"{filters['month']:02d}")

    if filters["category"] is not None:
        clauses.append("category = ?")
        parameters.append(filters["category"])

    return " AND ".join(clauses), parameters
