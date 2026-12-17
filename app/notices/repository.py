from datetime import date

from flask import g

from app.common.errors import BusinessError
from app.db import get_db
from app.common.clock import now

JOIN = """
    FROM notifications n LEFT JOIN activities a ON a.id=n.activity_id
    JOIN recipients r ON n.id=r.notice_id WHERE n.sender_id=?
"""
FIELDS = """
    n.withdrawn_at,n.pinned,n.id,n.title,n.kind,n.parent_id,
    CASE WHEN n.withdrawn_at IS NULL THEN n.body END body,n.scope,n.activity_id,
    a.title AS activity_title,a.status AS activity_status,n.sent_at,
    count(*) AS count,count(r.read_at) AS read_count,count(*)-count(r.read_at) AS unread_count
"""


def activities():
    return [dict(row) for row in get_db().execute("""
        SELECT id,title,status,start_at FROM activities
        WHERE (owner_id=? OR id IN (SELECT activity_id FROM collaborators
        WHERE user_id=? AND task='notice' AND expires_at>?)) AND status!='draft' ORDER BY start_at DESC,id DESC
    """, (g.user["id"],g.user["id"],now()))]


def detail(nid):
    row = get_db().execute(f"SELECT {FIELDS} {JOIN} AND n.id=? GROUP BY n.id", (g.user["id"], nid)).fetchone()
    if not row:
        raise BusinessError("RES01")
    labels=[dict(name=r[0][:1]+"同学", suffix=r[1][-4:],read_at=r[2]) for r in get_db().execute(
        """SELECT u.name,coalesce(u.student_no,u.account),r.read_at FROM recipients r
           JOIN users u ON u.id=r.user_id WHERE r.notice_id=? ORDER BY u.id""",(nid,))]
    return dict(row,members=labels)


def history(filters):
    conditions = []
    args = [g.user["id"]]
    kind = filters.get("kind")
    if kind:
        if kind not in ("activity", "campus", "college"):
            raise BusinessError("REQ04")
        conditions.append("(CASE WHEN n.kind='campus' AND n.scope!='全校' THEN 'college' ELSE n.kind END)=?")
        args.append(kind)
    if filters.get("activity_id"):
        conditions.append("n.activity_id=?")
        args.append(filters["activity_id"])
    if filters.get("q", "").strip():
        conditions.append("(instr(n.title,?) OR instr(a.title,?))")
        args.extend([filters["q"].strip()] * 2)
    try:
        start, end = filters.get("from_date"), filters.get("to_date")
        if start and end and start > end:
            raise ValueError
        for value, sign in ((start, ">="), (end, "<=")):
            if value:
                conditions.append(f"substr(n.sent_at,1,10){sign}?")
                args.append(date.fromisoformat(value).isoformat())
        page = int(filters.get("page", 1))
        if page < 1:
            raise ValueError
    except ValueError as exc:
        raise BusinessError("REQ04") from exc
    sql = JOIN + "".join(" AND " + condition for condition in conditions)
    db = get_db()
    total = db.execute("SELECT count(DISTINCT n.id)" + sql, args).fetchone()[0]
    page = min(page, max(1, (total + 19) // 20))
    items = db.execute(f"SELECT {FIELDS} {sql} GROUP BY n.id ORDER BY n.sent_at DESC,n.id DESC LIMIT 20 OFFSET ?",
                       (*args, (page-1)*20)).fetchall()
    return {"items": items, "page": page, "total": total}
