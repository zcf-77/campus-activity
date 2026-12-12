from flask import g, request

from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from . import bp, service
from .access import venue
from .requests import close_manual


@bp.post("/api/activities/<int:id>/checkins")
@require("student")
def submit(id):
    body = request.get_json()
    if request.args or body.keys() - {"checkin_code"}:
        raise BusinessError("REQ01")
    data = service.submit(id, g.user["id"], body.get("checkin_code"))
    if data["replayed"]:
        return ok(data, "已签到")
    return ok(data, "签到成功", status=201)


@bp.get("/api/admin/activities/<int:id>/code")
@require("admin")
def code(id):
    if request.args or request.get_data():
        raise BusinessError("REQ01")
    return ok(service.code(id, g.user["id"]))


@bp.get("/api/admin/activities/<int:id>/attendance")
@require("admin")
def attendance(id):
    from app.activities.repository import members
    from app.common import clock
    from app.db import get_db
    args = request.args
    state = args.get("state", "active")
    if (args.keys() - {"q", "state", "full_screen"} or args.get("full_screen", "0") not in ("0", "1")
            or state not in ("active", "present", "absent", "withdrawn")):
        raise BusinessError("REQ04")
    db = get_db()
    a = venue(db, id, g.user["id"])
    if a["status"] == "draft":
        raise BusinessError("ACT11")
    manual, onsite, total = db.execute("""
        SELECT COUNT(CASE WHEN c.method='manual' THEN 1 END),
               COUNT(CASE WHEN c.method='code' THEN 1 END), COUNT(*)
        FROM registrations r LEFT JOIN checkins c ON c.registration_id=r.id
        WHERE r.activity_id=? AND r.withdrawn_at IS NULL""", (id,)).fetchone()
    result = dict(registered=total, manual=manual, onsite=onsite, checked=manual+onsite,
                  absent=total-manual-onsite, checkin_start=a["checkin_start"],
                  checkin_end=a["checkin_end"], now=clock.now(), status=a["status"])
    if args.get("full_screen") != "1":
        result["members"] = members(db, id, state, args.get("q", "").strip().casefold())
    return ok(result)


@bp.post("/api/admin/activities/<int:id>/checkins")
@require("admin")
def manual(id):
    from app.common import clock, v2
    from app.db import transaction
    body = request.get_json()
    rid, reason = body.get("registration_id"), body.get("reason")
    if request.args or body.keys() - {"registration_id", "reason"} or type(rid) is not int or not 0 < rid < 2**63:
        raise BusinessError("REQ01")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise BusinessError("CHK07")
    with transaction() as db:
        uid = g.user["id"]
        a = venue(db, id, uid, "checkin")
        if a["owner_id"] != uid:
            raise BusinessError("AUTH03")
        row = db.execute("""SELECT r.student_id,c.id checkin_id,c.method,c.checked_at FROM registrations r
            LEFT JOIN checkins c ON c.registration_id=r.id
            WHERE r.id=? AND r.activity_id=? AND r.withdrawn_at IS NULL""", (rid, id)).fetchone()

        def confirm():
            stamp = clock.now()
            if a["status"] == "cancelled":
                raise BusinessError("ACT10")
            if not row or a["status"] != "published" or stamp < a["start_at"]:
                raise BusinessError("CHK06")
            if row["checkin_id"]:
                return dict(row)
            number = db.execute("""INSERT INTO checkins(registration_id,checked_at,method,operator_id,reason)
                                   VALUES(?,?,'manual',?,?)""", (rid, stamp, uid, reason.strip())).lastrowid
            close_manual(db, rid, number, uid, reason.strip(), stamp)
            v2.audit(db, "manual", "activity", id, dict(registration_id=rid, checkin_id=number))
            v2.notify(db, "system", "补签成功", f"《{a['title']}》已由管理员补签。",
                      [row["student_id"]], f"checked:{number}", id)
            return dict(checkin_id=number, replayed=False)

        result = v2.once(db, "manual", body, confirm)
        entry = db.execute("SELECT id checkin_id,method,checked_at FROM checkins WHERE registration_id=?",
                           (rid,)).fetchone()
        return ok(dict(entry, replayed=result.get("replayed", True)))
