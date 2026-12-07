import sqlite3

from app.common import clock, v2
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import repository


def decorate(activity: dict, now: str) -> dict:
    activity["remaining"] = activity["capacity"] - activity["registered_count"]
    if activity["status"] == "settled":
        phase = "已结算"
    elif now < activity["reg_start"]:
        phase = "待报名"
    elif now < activity["reg_end"]:
        phase = "报名中" if activity["remaining"] else "已满"
    elif now < activity["start_at"]:
        phase = "待开始"
    elif now < activity["end_at"]:
        phase = "进行中"
    else:
        phase = "待结算"
    activity["phase"] = phase
    activity["can_register"] = phase == "报名中" and not activity["registration_id"]
    activity["can_checkin"] = bool(
        activity["registration_id"] and not activity["checkin_id"]
        and activity["checkin_start"] <= now < activity["checkin_end"]
    )
    return activity


def _receipt(activity: dict, replayed: bool) -> dict:
    return {
        "activity_id": activity["id"],
        "registration_id": activity["registration_id"],
        "registered_at": activity["registered_at"],
        "remaining": activity["capacity"] - activity["registered_count"],
        "replayed": replayed,
    }


def prepare(db, a, uid):
    overlaps = [dict(r) for r in db.execute("""
        SELECT a.id, a.title, a.start_at start_time, a.end_at end_time
        FROM registrations r JOIN activities a ON a.id=r.activity_id
        WHERE r.student_id=? AND r.withdrawn_at IS NULL AND a.status='published'
          AND a.id<>? AND a.start_at<? AND a.end_at>? ORDER BY a.start_at,a.id""",
        (uid, a["id"], a["end_at"], a["start_at"]))]
    batch = db.execute("SELECT MAX(id) FROM registrations WHERE activity_id=? AND student_id=?",
                       (a["id"], uid)).fetchone()[0]
    return dict(activity_id=a["id"], version=a["version"], batch=batch, conflicts=overlaps)


def can_join(a, stamp):
    if a["status"] == "cancelled":
        raise BusinessError("ACT10")
    if a["registration_id"]:
        return
    if stamp < a["reg_start"]:
        raise BusinessError("REG01")
    if stamp >= a["reg_end"] or a["status"] == "settled":
        raise BusinessError("REG02")
    if a["registered_count"] >= a["capacity"]:
        raise BusinessError("REG03")


def register(activity_id, student_id, body):
    try:
        with transaction() as db:
            a = repository.visible(db, activity_id, student_id)

            def join():
                now = clock.now()
                can_join(a, now)
                if a["registration_id"]:
                    return _receipt(a, True)
                state = prepare(db, a, student_id)
                v2.verify(body.get("preview_token"), state)
                if state["conflicts"] and body.get("confirmed") is not True:
                    raise BusinessError("REG04")
                rid = repository.insert(db, activity_id, student_id, now)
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
            db.execute("UPDATE registrations SET withdrawn_at=? WHERE id=?", (now, rid))
            v2.audit(db, "withdraw", "registration", rid)
            v2.notify(db, "system", "已取消报名", f"已退出《{a['title']}》，名额已释放。",
                      [uid], f"withdraw:{rid}", aid)
            return {"registration_id": rid}

        v2.once(db, "withdraw", {"id": rid}, leave)
        return dict(db.execute("""
            SELECT r.id registration_id,r.withdrawn_at,
                   a.capacity-(SELECT COUNT(*) FROM registrations
                       WHERE activity_id=a.id AND withdrawn_at IS NULL) remaining
            FROM registrations r JOIN activities a ON r.activity_id=a.id
            WHERE r.id=? AND r.student_id=? AND r.activity_id=?""", (rid, uid, aid)).fetchone(),
                    can_register=clock.now() < a["reg_end"] and a["registration_id"] in (None, rid) and a["status"] == "published")
