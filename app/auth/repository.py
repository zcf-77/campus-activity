from app.db import get_db


def owner(db, identifier, exclude=0):
    norm = identifier.strip().casefold()
    if not norm:
        return None
    # 历史账号可能没有索引。SQLite lower 只处理 ASCII，非 ASCII 仍按注册时的规则比较。
    row = db.execute("""SELECT u.* FROM identifiers i JOIN users u ON i.user_id=u.id
                        WHERE i.normalized=? AND u.id<>?""", (norm,exclude)).fetchone()
    keys = ("account","student_no","email","mobile")
    if row and any((row[k] or "").casefold()==norm for k in keys):
        return row
    row = db.execute("""SELECT * FROM users WHERE id<>? AND ? IN
                     (lower(account),lower(student_no),lower(email),mobile)""",(exclude,norm)).fetchone()
    if row:
        return row
    for candidate in db.execute("""SELECT * FROM users WHERE id<>? AND
              (account GLOB '*[^ -~]*' OR student_no GLOB '*[^ -~]*' OR email GLOB '*[^ -~]*')""",(exclude,)):
        if any((candidate[k] or "").casefold()==norm for k in keys):
            return candidate
    return None


def by_account(account):
    return owner(get_db(),account)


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
