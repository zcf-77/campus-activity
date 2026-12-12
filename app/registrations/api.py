from flask import g, request

from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db
from . import bp, queue, repository, service


@bp.post("/api/activities/<int:id>/registration-preview")
@require("student")
def preflight(id):
    body = request.get_json()
    wid = body.get("wait_id")
    if request.args or body.keys() - {"wait_id"} or (wid is not None and (type(wid) != int or wid <= 0)):
        raise BusinessError("REQ01")
    uid = g.user["id"]
    db = get_db()
    a = repository.visible(db, id, uid)
    service.can_join(a, clock.now(), db, uid, wid)
    state = service.prepare(db, a, uid, wid)
    return ok(dict(conflicts=state["conflicts"], preview_token=v2.preview(state)))


@bp.post("/api/activities/<int:id>/waitlist/<int:wid>/confirm")
@bp.post("/api/activities/<int:id>/registrations")
@require("student")
def register(id, wid=None):
    body = request.get_json()
    if request.args or body.keys() - {"confirmed", "preview_token"}:
        raise BusinessError("REQ01")
    data = service.register(id, g.user["id"], body, wid)
    return ok(data, "已报名" if data["replayed"] else "报名成功", 200 if data["replayed"] else 201)


@bp.post("/api/activities/<int:id>/registrations/<int:rid>/withdraw")
@require("student")
def withdraw(id, rid):
    if request.args or request.get_json() or not 0 < rid < 2**63:
        raise BusinessError("REQ01")
    return ok(service.withdraw(id, g.user["id"], rid))


@bp.post("/api/activities/<int:id>/waitlist")
@bp.post("/api/activities/<int:id>/waitlist/<int:wid>/leave")
@require("student")
def change_queue(id, wid=None):
    if request.args or request.get_json():
        raise BusinessError("REQ01")
    return ok(queue.change(id, g.user["id"], wid))


@bp.get("/api/activities/<int:id>/waitlist/me")
@require("student")
def my_queue(id):
    db = get_db()
    repository.visible(db, id, g.user["id"])
    return ok(queue.latest(db, id, g.user["id"]))
