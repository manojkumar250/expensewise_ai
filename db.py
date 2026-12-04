import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()


def init_db():
    database = get_db()
    schema_path = Path(__file__).with_name("schema.sql")
    database.executescript(schema_path.read_text(encoding="utf-8"))
    transaction_columns = {
        row["name"] for row in database.execute("PRAGMA table_info(transactions)")
    }
    if "payment_method" not in transaction_columns:
        database.execute(
            "ALTER TABLE transactions "
            "ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Other'"
        )
    database.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
