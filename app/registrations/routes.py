from datetime import date, timedelta

from flask import g, render_template, request, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES
from . import bp
from .student import notices, paginate, query_filters, read_events


CATALOG = {"status", "date", "period", "category", "q", "page", "eligible", "location"}


def _status():
    status = request.args.get("status", "all")
    if status not in ("all", "open"):
        raise BusinessError("REQ04")
    return status


@bp.get("/activities")
@require("student")
def list_page():
    if request.args.keys() - CATALOG:
        raise BusinessError("REQ01")
    filters, page = query_filters(request.args, {"all", "open"})
    now = clock.now()
    if filters.get("eligible", "1") != "1":
        raise BusinessError("REQ04")
    activities = read_events(g.user["id"], now, filters=filters)
    boundary = clock.next_boundary(activities, now)
    if filters.get("period"):
        midnight = str(date.fromisoformat(now[:10]) + timedelta(days=1)) + " 00:00:00"
        boundary = min(boundary, midnight) if boundary else midnight
        filters["date"] = ""
    if filters["status"] == "open":
        activities = [a for a in activities if a["open"]]
    return render_template("registrations/list.html", **paginate(activities, page),
                           filters=filters, categories=CATEGORIES, server_now=now, boundary=boundary)


@bp.get("/activities/<int:id>")
@require("student")
def detail(id):
    if request.args.keys() - (CATALOG | {"from"}):
        raise BusinessError("REQ01")
    source = request.args.get("from", "list")
    if source == "list":
        params = request.args.to_dict()
        params.pop("from", None)
        params["status"] = _status()
        query_filters(params, {"open", "all"})
        back_url = url_for("registrations.list_page", **params)
    elif source in ("home", "points", "registrations", "messages") and request.args.keys() == {"from"}:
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
    if request.args.keys() - {"status", "page", "activity_id"}:
        raise BusinessError("REQ01")
    filters, page = query_filters(request.args, {"all", "upcoming", "running", "ended", "cancelled", "queue", "due", "active", "uncredited"})
    now = clock.now()
    events = read_events(g.user["id"], now, mine=True)
    boundary = clock.next_boundary(events, now)
    status = filters["status"]
    target = request.args.get("activity_id")
    if target:
        if not target.isascii() or not target.isdigit() or len(target)>19 or not 0 < int(target) < 2**63:
            raise BusinessError("REQ04")
        events = [a for a in events if a["id"] == int(target)]
        if not events:
            raise BusinessError("RES01")
        # 消息可能在用户确认、放弃或过期后才打开，显示最新状态。
        if status == "queue" and not events[0]["queued"]:
            status = events[0]["group"]
    if status == "uncredited":
        events = [a for a in events if a["active"] and a["status"] == "settled" and not a["credited_at"]]
    elif status in ("due", "active"):
        key = "can_checkin" if status == "due" else "active"
        events = [a for a in events if a[key]]
        if status == "due":
            events.sort(key=lambda a: a["checkin_end"])
    elif status != "all":
        events = [a for a in events if a["group"] == status]
    if status in ("queue", "all"):
        events.sort(key=lambda a: (a["queue"].get("held_until") if a["queued"] else None) or "9999")
    return render_template("registrations/mine.html", **paginate(events, page, 20),
                           server_now=now, boundary=boundary, status=status)


from . import api  # noqa: E402, F401
