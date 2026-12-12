"""候补按同一事务中的序号递补。留位不等于报名。"""
from datetime import datetime, timedelta

from app.activities import scope
from app.common import clock, v2
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import repository


def latest(db, aid, uid):
    row = db.execute("""SELECT id,state,joined_at,held_until,registration_id,version,
                       (SELECT COUNT(*) FROM waitlist q WHERE q.activity_id=w.activity_id
                        AND q.state='waiting' AND q.id<=w.id) position
                       FROM waitlist w WHERE activity_id=? AND student_id=? ORDER BY id DESC LIMIT 1""",
                     (aid, uid)).fetchone()
    if not row:
        return {}
    result = dict(row)
    if result["state"] != "waiting":
        result["position"] = None
    return result


def close(db, row, state, now, rid=None):
    db.execute("""UPDATE waitlist SET state=?,closed_at=?,registration_id=?,version=version+1
                  WHERE id=? AND state IN ('waiting','held')""", (state, now, rid, row["id"]))
    v2.audit(db, "queue." + state, "waitlist", row["id"])


def process(db, aid):
    now = clock.now()
    a = db.execute("""SELECT title,status,capacity,reg_end,reg_start,wait_enabled FROM activities
                       WHERE id=?""", (aid,)).fetchone()
    rows = db.execute("""SELECT * FROM waitlist WHERE activity_id=? AND state IN ('waiting','held')
                         ORDER BY id""", (aid,)).fetchall()
    if not rows:
        return
    waiting = []
    free = a["capacity"] - db.execute("""SELECT COUNT(*) FROM registrations
                WHERE activity_id=? AND withdrawn_at IS NULL""", (aid,)).fetchone()[0]
    for row in rows:
        if a["status"] != "published" or not a["wait_enabled"]:
            state = "cancelled"
        elif now >= a["reg_end"] or (row["held_until"] and row["held_until"] <= now):
            state = "expired"
        elif not scope.eligible(db, aid, row["student_id"]):
            state = "invalid"
        else:
            if row["state"] == "waiting":
                waiting.append(row)
            else:
                free -= 1
            continue
        close(db, row, state, now)
        reason = {"expired":"确认时间或报名时间已截止", "invalid":"当前不符合报名范围",
                  "cancelled":"活动或候补已取消"}[state]
        v2.notify(db, "system", "候补已结束", f"《{a['title']}》{reason}。",
                  [row["student_id"]], f"queue.close:{row['id']}", aid)
    if not waiting or free <= 0 or now < a["reg_start"]:
        return
    deadline = min(a["reg_end"], str(datetime.fromisoformat(now) + timedelta(minutes=15)))
    for row in waiting[:free]:
        db.execute("""UPDATE waitlist SET state='held',held_until=?,version=version+1 WHERE id=?""",
                   (deadline, row["id"]))
        v2.notify(db, "system", "候补已留位", f"《{a['title']}》已留位，请于 {deadline} 前确认报名。",
                  [row["student_id"]], f"queue.hold:{row['id']}", aid)
        v2.audit(db, "queue.hold", "waitlist", row["id"])


def scan():
    ids = get_db().execute("""SELECT DISTINCT activity_id FROM waitlist
                              WHERE state IN ('waiting','held')""").fetchall()
    if ids:
        with transaction() as db:
            for row in ids:
                process(db, row[0])


def release(db, uid):
    ids = db.execute("""SELECT activity_id FROM waitlist WHERE state IN ('waiting','held')
                        AND student_id=? UNION SELECT activity_id FROM registrations
                        WHERE student_id=? AND withdrawn_at IS NOT NULL""", (uid, uid)).fetchall()
    for row in ids:
        process(db, row[0])


def change(aid, uid, wid=None):
    with transaction() as db:
        process(db, aid)
        a = repository.visible(db, aid, uid)
        def apply():
            row = latest(db, aid, uid)
            if wid is not None:
                if row.get("id") != wid or row["state"] not in ("held", "waiting"):
                    raise BusinessError("WAIT01")
                close(db, row, "left", clock.now())
                process(db, aid)
                return {"id": wid}
            if row.get("state") in ("held", "waiting"):
                return {"id": row["id"]}
            now = clock.now()
            if not scope.eligible(db, aid, uid):
                raise BusinessError("AUTH03")
            if (a["registration_id"] or not a["wait_enabled"] or a["status"] != "published"
                    or not a["reg_start"] <= now < a["reg_end"]
                    or a["registered_count"] + a["held"] < a["capacity"]):
                raise BusinessError("WAIT01")
            number = db.execute("""INSERT INTO waitlist(activity_id,student_id,joined_at,state)
                                   VALUES(?,?,?,'waiting')""", (aid, uid, now)).lastrowid
            v2.audit(db, "queue.join", "waitlist", number)
            return {"id": number}

        result = v2.once(db, "queue.leave" if wid is not None else "queue.join", {}, apply)
        current = latest(db, aid, uid)
        if current.get("id") != result["id"]:
            raise BusinessError("WAIT01")
        return current
