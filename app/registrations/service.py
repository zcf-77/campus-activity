import sqlite3

from app.activities import scope
from app.common import clock, v2
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import queue, repository


def _receipt(activity: dict, replayed: bool) -> dict:
    return {
        "activity_id": activity["id"],
        "registration_id": activity["registration_id"],
        "registered_at": activity["registered_at"],
        "remaining": activity["capacity"] - activity["registered_count"] - activity["held"],
        "replayed": replayed,
    }


def prepare(db, a, uid, wid=None):
    overlaps = [dict(r) for r in db.execute("""
        SELECT a.id, a.title, a.start_at start_time, a.end_at end_time
        FROM registrations r JOIN activities a ON a.id=r.activity_id
        WHERE r.student_id=? AND r.withdrawn_at IS NULL AND a.status='published'
          AND a.id<>? AND a.start_at<? AND a.end_at>? ORDER BY a.start_at,a.id""",
        (uid, a["id"], a["end_at"], a["start_at"]))]
    batch = db.execute("SELECT MAX(id) FROM registrations WHERE activity_id=? AND student_id=?",
                       (a["id"], uid)).fetchone()[0]
    # 普通报名有余位时，也要把本人已获留位绑定到预览，避免一次报名占两个名额。
    if wid is None:
        row = queue.latest(db, a["id"], uid)
        if row.get("state") == "held":
            wid = row["id"]
    return dict(activity_id=a["id"], version=a["version"], batch=batch, conflicts=overlaps, hold=wid)


def can_join(a, stamp, db, uid, wid=None):
    if a["status"] == "cancelled":
        raise BusinessError("ACT10")
    if wid is not None:
        row = queue.latest(db, a["id"], uid)
        if row.get("id") != wid or (row.get("registration_id") != a["registration_id"]
                                    or (not a["registration_id"] and
                                        (row["state"] != "held" or stamp >= row["held_until"]))):
            raise BusinessError("WAIT01")
    if a["registration_id"]:
        return
    if not scope.eligible(db, a["id"], uid):
        raise BusinessError("AUTH03")
    if stamp < a["reg_start"]:
        raise BusinessError("REG01")
    if stamp >= a["reg_end"] or a["status"] == "settled":
        raise BusinessError("REG02")
    if a["registered_count"] + a["held"] - int(wid is not None) >= a["capacity"]:
        raise BusinessError("REG03")


def register(activity_id, student_id, body, wid=None):
    try:
        with transaction() as db:
            queue.process(db, activity_id)
            a = repository.visible(db, activity_id, student_id)

            def join():
                now = clock.now()
                can_join(a, now, db, student_id, wid)
                if a["registration_id"]:
                    return _receipt(a, True)
                state = prepare(db, a, student_id, wid)
                v2.verify(body.get("preview_token"), state)
                if state["conflicts"] and body.get("confirmed") is not True:
                    raise BusinessError("REG04")
                rid = repository.insert(db, activity_id, student_id, now)
                if state["hold"] is not None:
                    queue.close(db, {"id": state["hold"]}, "confirmed", now, rid)
                    a["held"] -= 1
                a.update(registration_id=rid, registered_at=now, registered_count=a["registered_count"] + 1)
                v2.audit(db, "register", "registration", rid)
                v2.notify(db, "system", "报名成功", f"已报名《{a['title']}》，请按时参加。",
                          [student_id], f"registered:{rid}", activity_id)
                if a["registered_count"] == a["capacity"]:
                    v2.notify(db, "system", "活动已满员", f"《{a['title']}》报名人数已达上限。",
                              [a["owner_id"]], f"full:{activity_id}", activity_id)
                return _receipt(a, False)

            result = v2.once(db, "register", body, join)
            if result["registration_id"] != a["registration_id"]:
                raise BusinessError("REV01")
            return _receipt(a, result.get("replayed", True))
    except sqlite3.Error:
        try:
            activity = repository.visible(get_db(), activity_id, student_id)
        except sqlite3.Error as error:
            raise BusinessError("SYS02") from error
        if activity["registration_id"]:
            return _receipt(activity, True)
        raise BusinessError("SYS01")


def withdraw(aid, uid, rid):
    with transaction() as db:
        a = repository.visible(db, aid, uid)

        def leave():
            if a["status"] == "cancelled":
                raise BusinessError("ACT10")
            now = clock.now()
            if (a["registration_id"] != rid or a["checkin_id"] or now >= a["start_at"]
                    or not (a["reg_start"] <= now < a["reg_end"] or a["change_exit"])):
                raise BusinessError("REG05")
            db.execute("UPDATE registrations SET withdrawn_at=?,change_exit=0,version=version+1 WHERE id=?", (now, rid))
            queue.process(db, aid)
            v2.audit(db, "withdraw", "registration", rid)
            v2.notify(db, "system", "已取消报名", f"已退出《{a['title']}》，名额已释放。",
                      [uid], f"withdraw:{rid}", aid)
            return {"registration_id": rid}

        v2.once(db, "withdraw", {"id": rid}, leave)
        current = repository.visible(db, aid, uid)
        return dict(db.execute("""
            SELECT r.id registration_id,r.withdrawn_at,
                   a.capacity-(SELECT COUNT(*) FROM registrations
                       WHERE activity_id=a.id AND withdrawn_at IS NULL)
                       -(SELECT COUNT(*) FROM waitlist WHERE activity_id=a.id AND state='held') remaining
            FROM registrations r JOIN activities a ON r.activity_id=a.id
            WHERE r.id=? AND r.student_id=? AND r.activity_id=?""", (rid, uid, aid)).fetchone(),
                    can_register=bool(a["reg_start"] <= clock.now() < a["reg_end"]
                                      and not current["registration_id"] and a["status"] == "published"
                                      and current["registered_count"] + current["held"] < a["capacity"]
                                      and scope.eligible(db, aid, uid)))
