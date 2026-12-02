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
