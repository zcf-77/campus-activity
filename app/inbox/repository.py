from flask import g

from app.common.clock import now
from app.common.errors import BusinessError
from app.db import get_db, transaction

KINDS = {"activity": "活动通知", "system": "系统通知", "campus": "校园公告", "college": "学院通知"}
JOIN = " FROM notifications n JOIN recipients r ON r.notice_id=n.id WHERE r.user_id=?"


def summary():
    result = get_db().execute("""
        SELECT count(CASE WHEN read_at IS NULL AND n.withdrawn_at IS NULL THEN 1 END) AS unread_count,coalesce(max(notice_id),0) AS through_id
        FROM recipients JOIN notifications n ON n.id=notice_id WHERE user_id=?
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
        sql += " AND (CASE WHEN n.kind='campus' AND n.scope!='全校' THEN 'college' ELSE n.kind END)=?"
        args.append(kind)
    if unread == "1":
        sql += " AND r.read_at IS NULL AND n.withdrawn_at IS NULL"
    db = get_db()
    count = db.execute("SELECT count(*)" + sql, args).fetchone()[0]
    page = min(page, max(1, (count+19)//20))
    items = db.execute("""
        SELECT n.id,CASE WHEN n.kind='campus' AND n.scope!='全校' THEN 'college' ELSE n.kind END kind,
        n.activity_id,n.pinned,n.withdrawn_at,CASE WHEN n.withdrawn_at IS NULL THEN n.title ELSE '通知已撤回' END title,
        CASE WHEN n.withdrawn_at IS NULL THEN substr(n.body,1,90) ELSE '' END AS summary,n.sent_at,
        coalesce(r.read_at,n.withdrawn_at) AS read_at
        """ + sql + " ORDER BY n.pinned DESC,n.sent_at DESC,n.id DESC LIMIT 20 OFFSET ?", (*args, (page-1)*20))
    return {**stats, "items": [dict(row) for row in items], "total": count, "page": page}


def detail(nid):
    db = get_db()
    row = db.execute("SELECT n.id,n.kind,n.activity_id,n.title,n.body,n.sent_at,r.read_at" +
                     JOIN + " AND n.id=? AND n.withdrawn_at IS NULL", (g.user["id"], nid)).fetchone()
    if not row:
        raise BusinessError("RES01")
    aid = row["activity_id"]
    url = None
    activity = db.execute("SELECT status,owner_id FROM activities WHERE id=?", (aid,)).fetchone()
    if activity and g.user["role"] == "admin" and activity["owner_id"] == g.user["id"]:
        url = f"/admin/activities/{aid}"
    if activity and g.user["role"] == "student":
        if row["kind"] == "system" and row["title"] == "候补已留位" and db.execute(
            "SELECT 1 FROM waitlist WHERE student_id=? AND activity_id=? AND state='held' AND held_until>?",
            (g.user["id"], aid, now())).fetchone():
            url = f"/me/registrations?status=queue#offer-{aid}"
        elif row["kind"] == "system" and "积分到账" in row["title"]:
            url = "/me/points"
        elif activity["status"] in ("published", "settled") or (activity["status"] == "cancelled"
                and db.execute("SELECT 1 FROM registrations WHERE student_id=? AND activity_id=?",
                               (g.user["id"], aid)).fetchone()):
            url = f"/activities/{aid}?from=messages"
    if row["kind"] == "system" and any(word in row["title"] for word in ("申请","申诉","审核")):
        url = "/me/tickets" if g.user["role"] == "student" else "/admin/reviews"
    if row["title"] in ("待办提醒","超时待办") and g.user["role"]=="admin":
        url="/admin/reviews"
    if row["title"]=="定时通知待复核" and g.user["role"]=="admin":
        url="/admin/notices"
    return {**row, "url": url}


def mark(nid):
    with transaction() as db:
        uid = g.user["id"]
        row = db.execute("SELECT read_at FROM recipients JOIN notifications n ON n.id=notice_id WHERE user_id=? AND notice_id=? AND n.withdrawn_at IS NULL", (uid, nid)).fetchone()
        if not row:
            raise BusinessError("RES01")
        read_at = row["read_at"] or now()
        db.execute("UPDATE recipients SET read_at=? WHERE user_id=? AND notice_id=? AND read_at IS NULL",
                   (read_at, uid, nid))
        return {"read_at": read_at, **summary()}


def mark_all(through, kind=""):
    if not isinstance(kind, str) or kind and kind not in KINDS:
        raise BusinessError("REQ04")
    with transaction() as db:
        if type(through) is not int or through < 0 or through > summary()["through_id"]:
            raise BusinessError("REQ01")
        count = db.execute("""UPDATE recipients SET read_at=? WHERE user_id=? AND read_at IS NULL
            AND notice_id<=? AND notice_id IN (SELECT id FROM notifications WHERE withdrawn_at IS NULL
            AND (?='' OR CASE WHEN kind='campus' AND scope!='全校' THEN 'college' ELSE kind END=?))""",
            (now(), g.user["id"], through, kind, kind)).rowcount
        return {"changed": count, **summary()}
