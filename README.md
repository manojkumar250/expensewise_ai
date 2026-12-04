# ExpenseWise AI

ExpenseWise AI is a private, local-first personal finance tracker. It brings transaction management, monthly budgets, reports, and explainable financial insights together in a responsive Flask application. Financial analysis runs against the signed-in user's SQLite data; the app does not connect to an external AI provider.

## Features

- Registration, login, hashed passwords, and protected personal pages.
- Income and expense creation, editing, filtering, and deletion.
- A dashboard with income, expense, balance, recent activity, and financial health.
- Monthly category budgets, progress tracking, and 80%/over-budget alerts.
- Monthly and yearly reports, charts, category breakdowns, and CSV downloads.
- A local rule-based assistant for spending summaries, suggestions, comparisons, estimates, and statistical outlier checks.
- Responsive navigation, forms, cards, charts, and horizontally scrollable tables.

## Technologies

- Python 3.9+
- Flask 3.x
- SQLite
- Jinja templates, HTML, CSS, and vanilla JavaScript
- Chart.js 4 (loaded from jsDelivr for reports)

## Project structure

```text
ExpensewiseAI/
├── app.py                  # Flask app factory, dashboard, and CLI command
├── auth.py                 # Registration, login, logout, and auth helpers
├── assistant.py            # Local assistant route
├── budgets.py              # Budget routes and calculations
├── config.py               # Environment-based configuration
├── db.py                   # SQLite connections and initialization
├── reports.py              # Reports and CSV exports
├── report_filters.py       # Validated date/category filters
├── transactions.py         # Transaction routes and validation
├── schema.sql              # SQLite table definitions
├── services/
│   └── ai_insights.py      # Deterministic local financial analysis
├── static/
│   ├── css/style.css
│   └── js/                 # Shared, assistant, report, and form behavior
├── templates/              # Jinja pages
├── tests/
│   └── test_app.py         # Flask integration and feature tests
├── instance/               # Default local database location
└── requirements.txt
```

## Installation

In PowerShell, from the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Set a stable, private Flask signing key before running the app. Generate a random value rather than reusing the example:

```powershell
$env:EXPENSEWISE_SECRET_KEY = "replace-with-a-long-random-secret"
```

When no environment key is supplied, the app generates a random process-local key; sessions will be invalidated when that process restarts. For a persistent deployment, configure `EXPENSEWISE_SECRET_KEY` through the deployment environment and do not commit it.

Optionally override the database path with `EXPENSEWISE_DATABASE`. By default the database is `instance/expensewise.sqlite3`.

## Initialize and run

Create or update the SQLite schema, then start the development server:

```powershell
flask --app app init-db
flask --app app run --debug
```

Open `http://127.0.0.1:5000/register` to create an account, then sign in at `/login`. `init-db` is safe to rerun and adds the `payment_method` column to older transaction tables when needed.

## Testing

Run the complete test suite from the project root:

```powershell
python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and cover authentication, ownership isolation, transaction and budget validation, dashboard calculations, reports, CSV export, assistant analysis, and database initialization.

## Screenshots

Screenshots can be added here as the application is run in a browser. Suggested captures:

- Dashboard with budget progress and recent transactions.
- Reports page showing filters and charts.
- Local financial assistant page.
