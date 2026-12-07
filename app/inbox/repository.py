from flask import g

from app.common.clock import now
from app.common.errors import BusinessError
from app.db import get_db, transaction

KINDS = {"activity": "活动通知", "system": "系统通知", "campus": "校园公告"}
JOIN = " FROM notifications n JOIN recipients r ON r.notice_id=n.id WHERE r.user_id=?"


def summary():
    result = get_db().execute("""
        SELECT count(*)-count(read_at) AS unread_count,coalesce(max(notice_id),0) AS through_id
        FROM recipients WHERE user_id=?
    """, (g.user["id"],)).fetchone()
    return dict(result)


def messages(filters):
    if filters.keys() - {"kind", "unread", "page", "notice_id"}:
        raise BusinessError("REQ04")
    kind = filters.get("kind", "")
    unread = filters.get("unread", "0")
    if (kind and kind not in KINDS) or unread not in ("0", "1"):
        raise BusinessError("REQ04")
    try:
        page = int(filters.get("page", 1))
        if page < 1:
            raise ValueError
    except ValueError as exc:
        raise BusinessError("REQ04") from exc
    stats = summary()
    sql = JOIN + " AND n.id<=?"
    args = [g.user["id"], stats["through_id"]]
    if kind:
        sql += " AND n.kind=?"
        args.append(kind)
    if unread == "1":
        sql += " AND r.read_at IS NULL"
    db = get_db()
    count = db.execute("SELECT count(*)" + sql, args).fetchone()[0]
    page = min(page, max(1, (count+19)//20))
    items = db.execute("""
        SELECT n.id,n.kind,n.activity_id,n.title,substr(n.body,1,90) AS summary,n.sent_at,r.read_at
        """ + sql + " ORDER BY n.sent_at DESC,n.id DESC LIMIT 20 OFFSET ?", (*args, (page-1)*20))
    return {**stats, "items": [dict(row) for row in items], "total": count, "page": page}


def detail(nid):
    db = get_db()
    row = db.execute("SELECT n.id,n.kind,n.activity_id,n.title,n.body,n.sent_at,r.read_at" +
                     JOIN + " AND n.id=?", (g.user["id"], nid)).fetchone()
    if not row:
        raise BusinessError("RES01")
    aid = row["activity_id"]
    url = None
    activity = db.execute("SELECT status,owner_id FROM activities WHERE id=?", (aid,)).fetchone()
    if activity and g.user["role"] == "admin" and activity["owner_id"] == g.user["id"]:
        url = f"/admin/activities/{aid}"
    if activity and g.user["role"] == "student":
        if row["kind"] == "system" and "积分到账" in row["title"]:
            url = "/me/points"
        elif activity["status"] in ("published", "settled") or (activity["status"] == "cancelled"
                and db.execute("SELECT 1 FROM registrations WHERE student_id=? AND activity_id=?",
                               (g.user["id"], aid)).fetchone()):
            url = f"/activities/{aid}?from=messages"
    return {**row, "url": url}


def mark(nid):
    with transaction() as db:
        uid = g.user["id"]
        row = db.execute("SELECT read_at FROM recipients WHERE user_id=? AND notice_id=?", (uid, nid)).fetchone()
        if not row:
            raise BusinessError("RES01")
        read_at = row["read_at"] or now()
        db.execute("UPDATE recipients SET read_at=? WHERE user_id=? AND notice_id=? AND read_at IS NULL",
                   (read_at, uid, nid))
        return {"read_at": read_at, **summary()}


def mark_all(through):
    with transaction() as db:
        if type(through) is not int or through < 0 or through > summary()["through_id"]:
            raise BusinessError("REQ01")
        count = db.execute("UPDATE recipients SET read_at=? WHERE user_id=? AND read_at IS NULL AND notice_id<=?",
                           (now(), g.user["id"], through)).rowcount
        return {"changed": count, **summary()}
