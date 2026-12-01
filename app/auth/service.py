from flask import session
from werkzeug.security import check_password_hash

from app.common.csrf import token
from .repository import by_account


def authenticate(account, password):
    if not 1 <= len(account) <= 32 or not password:
        return False
    row = by_account(account)
    if not row or not check_password_hash(row["password_hash"], password):
        return False
    session.clear()
    session["user_id"] = row["id"]
    token()
    return True
