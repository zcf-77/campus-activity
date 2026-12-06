from app.common.clock import now
from app.common.errors import BusinessError
from app.db import get_db

IDENTITY = ("student_no", "name", "college", "major", "class_name")
FIELDS = "id,account,student_no,name,college,major,class_name,version,enabled"


def student(uid):
    row = get_db().execute(f"SELECT {FIELDS} FROM users WHERE id=? AND role='student'", (uid,)).fetchone()
    if not row:
        raise BusinessError("RES01")
    return dict(row)


def pending(uid):
    return [dict(r) for r in get_db().execute("""
        SELECT a.id,a.title,a.start_at,a.end_at,r.id AS registration_id FROM registrations r
        JOIN activities a ON a.id=r.activity_id WHERE r.student_id=? AND r.withdrawn_at IS NULL
        AND a.status='published' AND a.end_at>? ORDER BY a.start_at,a.id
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
            f"SELECT DISTINCT {key} FROM users WHERE role='student' AND {key} IS NOT NULL ORDER BY 1")]
    if params.get("enabled"):
        if params["enabled"] not in ("0", "1"):
            raise BusinessError("REQ04")
        sql += " AND enabled=?"
        values.append(params["enabled"])
    return choices, pagination(sql, values, page, "coalesce(student_no,account),id")


def history(uid, tab, page):
    if tab == "points":
        sql = """
            SELECT a.title,p.amount,p.credited_at,p.id FROM point_records p
            JOIN checkins c ON p.checkin_id=c.id JOIN registrations r ON c.registration_id=r.id
            JOIN activities a ON r.activity_id=a.id WHERE r.student_id=?
        """
        return pagination(sql, [uid], page, "p.credited_at DESC,p.id DESC")
    sql = """
        SELECT a.title,a.status,a.start_at,r.registered_at,r.withdrawn_at,c.checked_at
        FROM registrations r JOIN activities a ON a.id=r.activity_id
        LEFT JOIN checkins c ON c.registration_id=r.id WHERE r.student_id=?
    """
    return pagination(sql, [uid], page, "r.registered_at DESC,r.id DESC")
