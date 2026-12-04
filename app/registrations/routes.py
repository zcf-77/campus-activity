from flask import g, render_template, request, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db
from . import bp, repository, service


def _status():
    status = request.args.get("status", "all")
    if status not in ("all", "open"):
        raise BusinessError("REQ04")
    return status


@bp.get("/activities")
@require("student")
def list_page():
    if request.args.keys() - {"status"}:
        raise BusinessError("REQ01")
    status = _status()
    now = clock.now()
    activities = [service.decorate(row, now)
                  for row in repository.catalog(get_db(), g.user["id"], now)]
    boundary = clock.next_boundary(activities, now)
    if status == "open":
        activities = [a for a in activities if a["phase"] == "报名中"]
    return render_template("registrations/list.html", activities=activities, status=status,
                           server_now=now, boundary=boundary)


@bp.get("/activities/<int:id>")
@require("student")
def detail(id):
    if request.args.keys() - {"from", "status"}:
        raise BusinessError("REQ01")
    source = request.args.get("from", "list")
    if source == "list":
        back_url = url_for("registrations.list_page", status=_status())
    elif source in ("registrations", "points") and "status" not in request.args:
        back_url = url_for(f"{source}.mine")
    else:
        raise BusinessError("REQ04")
    now = clock.now()
    activity = service.decorate(repository.visible(get_db(), id, g.user["id"]), now)
    return render_template("registrations/detail.html", activity=activity, server_now=now,
                           back_url=back_url)


@bp.get("/me/registrations")
@require("student")
def mine():
    if request.args:
        raise BusinessError("REQ01")
    now = clock.now()
    activities = [service.decorate(row, now)
                  for row in repository.mine(get_db(), g.user["id"])]
    return render_template("registrations/mine.html", activities=activities, server_now=now)


@bp.post("/api/activities/<int:id>/registrations")
@require("student")
def register(id):
    if request.args or request.get_json():
        raise BusinessError("REQ01")
    data = service.register(id, g.user["id"])
    if data["replayed"]:
        return ok(data, "已报名")
    return ok(data, "报名成功", status=201)
