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
    db = get_db()
    stats["filtered_unread"] = db.execute("SELECT count(*)" + sql +
        " AND r.read_at IS NULL AND n.withdrawn_at IS NULL", args).fetchone()[0]
    if unread == "1":
        sql += " AND r.read_at IS NULL AND n.withdrawn_at IS NULL"
    count = db.execute("SELECT count(*)" + sql, args).fetchone()[0]
    page = min(page, max(1, (count+19)//20))
    items = db.execute("""
        SELECT n.id,CASE WHEN n.kind='campus' AND n.scope!='全校' THEN 'college' ELSE n.kind END kind,
        n.activity_id,n.pinned,n.withdrawn_at,CASE WHEN n.withdrawn_at IS NULL THEN n.title ELSE '通知已撤回' END title,
        CASE WHEN n.withdrawn_at IS NULL THEN substr(n.body,1,90) ELSE '' END AS summary,n.sent_at,
        coalesce(r.read_at,n.withdrawn_at) AS read_at
        """ + sql + " ORDER BY n.pinned DESC,n.sent_at DESC,n.id DESC LIMIT 20 OFFSET ?", (*args, (page-1)*20))
    return {**stats, "items": [dict(row) for row in items], "total": count, "page": page}


def destination(db, row):
    uid = g.user["id"]
    admin = g.user["role"] == "admin"
    aid = row["activity_id"]
    key = row["event_key"] if row["kind"] == "system" else ""
    parts = (key or "").split(":")
    topic = parts[0]
    if topic == "ticket" and len(parts) >= 3:
        number = parts[2] if parts[1] in ("new", "alert", "provide", "release") else parts[1]
        if number.isdecimal():
            ticket = db.execute("SELECT applicant_id FROM tickets WHERE id=?", (number,)).fetchone()
            if ticket and ticket[0] == uid:
                return f"/me/tickets?id={number}", "查看申请"
            if ticket and admin:
                from app.accounts.reviews import eligible, QUERY
                record = db.execute(QUERY+" WHERE t.id=?", (number,)).fetchone()
                if record and eligible(record):
                    return f"/admin/reviews?id={number}", "前往审核"
        return None, None
    if admin and topic in ("transfer", "transfer-result"):
        return "/admin", "查看工作台"
    if admin and topic == "review-plan" and parts[-1].isdecimal():
        pending = db.execute("SELECT 1 FROM dispatch_plans WHERE owner_id=? AND id=? AND state='review'",
                             (uid, parts[-1])).fetchone()
        if pending:
            return f"/admin/notices#plan-{parts[-1]}", "核对定时通知"
        return None, None
    if topic == "nudge" and len(parts) == 3 and parts[1].isdecimal():
        original = db.execute("""SELECT 1 FROM notifications n JOIN recipients r ON r.notice_id=n.id
                               WHERE n.id=? AND r.user_id=? AND n.withdrawn_at IS NULL""",
                              (parts[1], uid)).fetchone()
        if original:
            path = "/admin/messages" if admin else "/me/messages"
            return f"{path}?notice_id={parts[1]}", "查看原通知"
        return None, None
    activity = db.execute("SELECT status,owner_id FROM activities WHERE id=?", (aid,)).fetchone()
    if not activity:
        return None, None
    if admin:
        if activity["owner_id"] != uid:
            return None, None
        if topic == "pending" and activity["status"] == "published":
            return f"/admin/settlements?activity_id={aid}", "核对结算"
        if topic in ("full", "checkin-open"):
            return f"/admin/attendance?activity_id={aid}", "查看名单"
        return f"/admin/activities/{aid}", "管理活动"
    if topic in ("queue.hold", "queue.close", "student-deadline"):
        return f"/me/registrations?status=queue&activity_id={aid}#offer-{aid}", "查看候补"
    if topic == "credit":
        return f"/me/points?activity_id={aid}", "查看积分"
    if activity["status"] in ("published", "settled") or (activity["status"] == "cancelled"
            and db.execute("""SELECT 1 FROM registrations WHERE student_id=? AND activity_id=?
                           UNION ALL SELECT 1 FROM waitlist WHERE student_id=? AND activity_id=?""",
                           (uid, aid, uid, aid)).fetchone()):
        return f"/activities/{aid}?from=messages", "查看活动"
    return None, None


def detail(nid):
    db = get_db()
    row = db.execute("""SELECT n.id,n.kind,n.activity_id,n.title,n.body,n.sent_at,r.read_at,
                        n.event_key,n.scope""" + JOIN + " AND n.id=? AND n.withdrawn_at IS NULL",
                     (g.user["id"], nid)).fetchone()
    if not row:
        raise BusinessError("RES01")
    url, label = destination(db, row)
    result = dict(row)
    result.pop("event_key")
    scope = result.pop("scope")
    if result["kind"] == "campus" and scope != "全校":
        result["kind"] = "college"
    return {**result, "url": url, "link_label": label}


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
