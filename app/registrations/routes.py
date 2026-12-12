from flask import g, render_template, request, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES
from . import bp
from .student import notices, paginate, query_filters, read_events


def _status():
    status = request.args.get("status", "all")
    if status not in ("all", "open"):
        raise BusinessError("REQ04")
    return status


@bp.get("/activities")
@require("student")
def list_page():
    if request.args.keys() - {"status", "date", "category", "q", "page", "eligible"}:
        raise BusinessError("REQ01")
    filters, page = query_filters(request.args, {"all", "open"})
    now = clock.now()
    if filters.get("eligible", "1") != "1":
        raise BusinessError("REQ04")
    activities = read_events(g.user["id"], now, filters=filters)
    boundary = clock.next_boundary(activities, now)
    if filters["status"] == "open":
        activities = [a for a in activities if a["open"]]
    return render_template("registrations/list.html", **paginate(activities, page),
                           filters=filters, categories=CATEGORIES, server_now=now, boundary=boundary)


@bp.get("/activities/<int:id>")
@require("student")
def detail(id):
    if request.args.keys() - {"from", "status"}:
        raise BusinessError("REQ01")
    source = request.args.get("from", "list")
    if source == "list":
        back_url = url_for("registrations.list_page", status=_status())
    elif source in ("home", "points", "registrations", "messages") and "status" not in request.args:
        back_url = {"home": "/home", "points": "/me/points", "registrations": "/me/registrations",
                    "messages": "/me/messages"}[source]
    else:
        raise BusinessError("REQ04")
    now = clock.now()
    hits = read_events(g.user["id"], now, event_id=id)
    if not hits:
        raise BusinessError("RES01")
    return render_template("registrations/detail.html", activity=hits[0], server_now=now,
                           back_url=back_url, source=source, messages=notices(g.user["id"], id))


@bp.get("/me/registrations")
@require("student")
def mine():
    if request.args.keys() - {"status", "page"}:
        raise BusinessError("REQ01")
    filters, page = query_filters(request.args, {"all", "upcoming", "running", "ended", "cancelled", "queue"})
    now = clock.now()
    events = read_events(g.user["id"], now, mine=True)
    boundary = clock.next_boundary(events, now)
    status = filters["status"]
    if status != "all":
        events = [a for a in events if a["group"] == status]
    return render_template("registrations/mine.html", **paginate(events, page, 20),
                           server_now=now, boundary=boundary, status=status)


from . import api  # noqa: E402, F401
