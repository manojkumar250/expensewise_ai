import os
import secrets


class Config:
    SECRET_KEY = os.environ.get("EXPENSEWISE_SECRET_KEY") or secrets.token_hex(32)
    DATABASE = os.environ.get("EXPENSEWISE_DATABASE")
