from app.db import get_db


def by_account(account):
    return get_db().execute("SELECT * FROM users WHERE account=?", (account,)).fetchone()


def profile(user_id):
    row = get_db().execute("SELECT id,account,name,role FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None
