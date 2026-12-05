from app.db import get_db


def by_account(account):
    return get_db().execute("SELECT * FROM users WHERE account=?", (account,)).fetchone()


def profile(user_id):
    row = get_db().execute("SELECT id,account,name,role,avatar_key,version,hide_time_help,enabled,session_version,must_change,temp_claimed,temp_expires_at FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    user = dict(row)
    user["grants"] = set()
    if user["role"] == "admin":
        user["grants"] = {r[0] for r in get_db().execute(
            "SELECT permission FROM admin_grants WHERE admin_id=?", (user_id,))}
    return user
