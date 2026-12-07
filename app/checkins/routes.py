from flask import g, request

from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from . import bp, service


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
    from app.activities.repository import members, owned
    from app.common import clock
    from app.db import get_db
    args = request.args
    state = args.get("state", "active")
    if (args.keys() - {"q", "state", "full_screen"} or args.get("full_screen", "0") not in ("0", "1")
            or state not in ("active", "present", "absent", "withdrawn")):
        raise BusinessError("REQ04")
    db = get_db()
    a = owned(db, id, g.user["id"])
    if a["status"] == "draft":
        raise BusinessError("ACT11")
    active = members(db, id, "active", "")
    manual = sum(m["method"] == "manual" for m in active)
    onsite = sum(m["method"] == "code" for m in active)
    result = dict(registered=len(active), manual=manual, onsite=onsite, checked=manual+onsite,
                  absent=len(active)-manual-onsite, checkin_start=a["checkin_start"],
                  checkin_end=a["checkin_end"], now=clock.now(), status=a["status"])
    if args.get("full_screen") != "1":
        result["members"] = members(db, id, state, args.get("q", "").strip().casefold())
    return ok(result)
