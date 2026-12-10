from app.db import get_db


def by_account(account):
    return get_db().execute("SELECT * FROM users WHERE ? IN (lower(account),lower(student_no),lower(email),mobile)", (account.casefold(),)).fetchone()


def profile(user_id):
    row = get_db().execute("SELECT id,dual,department,college,entry_year,major,class_name,account,name,role,avatar_key,version,hide_time_help,enabled,session_version,must_change,temp_claimed,temp_expires_at FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    user = dict(row)
    user["grants"] = set()
    if user["role"] == "admin":
        from app.accounts.policy import active
        user["grants"] = {r[0] for r in active(user_id)}
    return user
