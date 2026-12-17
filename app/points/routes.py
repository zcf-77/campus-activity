from app.db import get_db
from flask import g, render_template, request

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from . import bp, service


@bp.get("/me/points")
@require("student")
def mine():
    from .history import history
    return render_template("points/mine.html", **history(get_db(), g.user["id"], clock.now(), request.args))


@bp.get("/api/admin/activities/<int:id>/settlement")
@require("admin")
def preview(id):
    if request.args or request.get_data():
        raise BusinessError("REQ01")
    return ok(service.preview(id, g.user["id"]))


@bp.post("/api/admin/activities/<int:id>/settlement")
@require("admin")
def settle(id):
    if request.args or request.get_json().keys() - {"preview_token"}:
        raise BusinessError("REQ01")
    data = service.settle(id, g.user["id"], request.get_json())
    return ok(data, "已结算" if data["replayed"] else "结算成功")
