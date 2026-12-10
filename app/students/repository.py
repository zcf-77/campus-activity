from app.accounts.policy import can, scopes
from app.common.clock import now
from app.common.errors import BusinessError
from app.db import get_db

IDENTITY = ("student_no", "name", "college", "major", "class_name","entry_year")
FIELDS = "id,account,student_no,name,college,major,class_name,entry_year,version,enabled"


def authorize(college):
    if not can("student_manage") and (not college or college not in scopes()):
        raise BusinessError("AUTH03")


def student(uid):
    row = get_db().execute(f"SELECT {FIELDS} FROM users WHERE id=? AND role='student'", (uid,)).fetchone()
    if not row:
        raise BusinessError("RES01")
    authorize(row["college"])
    return dict(row)


def pending(uid):
    return [dict(r) for r in get_db().execute("""
        SELECT a.id,a.title,a.start_at,a.end_at,r.id AS registration_id FROM registrations r
        JOIN activities a ON a.id=r.activity_id WHERE r.student_id=? AND r.withdrawn_at IS NULL
        AND a.status='published' AND a.start_at>? AND NOT EXISTS (SELECT 1 FROM checkins WHERE registration_id=r.id) ORDER BY a.start_at,a.id
    """, (uid, now()))]


def pagination(sql, args, page, order):
    db = get_db()
    total = db.execute(f"SELECT count(*) FROM ({sql})", args).fetchone()[0]
    page = min(page, max(1, (total + 19) // 20))
    rows = db.execute(f"{sql} ORDER BY {order} LIMIT 20 OFFSET ?", (*args, (page-1)*20))
    return dict(items=[dict(r) for r in rows], total=total, page=page)


def directory(params, page):
    values = []
    sql = f"SELECT {FIELDS} FROM users WHERE role='student'"
    allowed = [] if can("student_manage") else sorted(scopes())
    restriction = " AND college IN (" + ",".join("?" for _ in allowed) + ")" if allowed else ""
    sql += restriction
    values.extend(allowed)
    query = params.get("q", "").strip()
    if query:
        sql += " AND (instr(name,?) OR instr(student_no,?) OR instr(account,?) OR instr(class_name,?))"
        values.extend([query]*4)
    choices = {}
    for key in ("college", "major", "class_name"):
        if params.get(key):
            sql += f" AND {key}=?"
            values.append(params[key])
        choices[key] = [r[0] for r in get_db().execute(
            f"SELECT DISTINCT {key} FROM users WHERE role='student' AND {key} IS NOT NULL{restriction} ORDER BY 1", allowed)]
    if params.get("enabled"):
        if params["enabled"] not in ("0", "1"):
            raise BusinessError("REQ04")
        sql += " AND enabled=?"
        values.append(params["enabled"])
    return choices, pagination(sql, values, page, "coalesce(student_no,account),id")


def history(uid, tab, page):
    if tab == "points":
        sql = """
            SELECT a.title,p.amount,p.credited_at,p.id FROM credit_ledger p
            JOIN activities a ON p.activity_id=a.id WHERE p.student_id=?
        """
        return pagination(sql, [uid], page, "p.credited_at DESC,p.id DESC")
    sql = """
        SELECT a.title,a.status,a.start_at,r.registered_at,r.withdrawn_at,c.checked_at
        FROM registrations r JOIN activities a ON a.id=r.activity_id
        LEFT JOIN checkins c ON c.registration_id=r.id WHERE r.student_id=?
    """
    return pagination(sql, [uid], page, "r.registered_at DESC,r.id DESC")
