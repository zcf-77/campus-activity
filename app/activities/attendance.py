from flask import g, render_template, request

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.db import get_db
from . import bp, repository, service
from .routes import STAGES, _all, _date, _overlaps, _paginate, _positive, _public, _roster


@bp.get("/admin/attendance")
@require("admin")
def attendance():
    args = request.args
    if args.keys() - {"activity_id", "title", "q", "state", "date", "page"}:
        raise BusinessError("REQ01")
    now = clock.now()
    title, day = args.get("title", "").strip().casefold(), _date()
    if len(title) > 100:
        raise BusinessError("REQ04")
    rows = _all(now)
    activities = [a for a in rows if _public(a)]
    current = None
    if args.get("activity_id"):
        number = _positive("activity_id")
        db = get_db()
        current = service.decorate(repository.owned(db, number, g.user["id"]), now)
        if current["status"] == "draft":
            raise BusinessError("ACT11")
        context = _roster(db, number)
    else:
        matches = [a for a in activities if title in a["title"].casefold()
                   and (not day or _overlaps(a, day))]
        context = _paginate(matches)
        context["registrations"] = sum(a["registered_count"] for a in matches)
    return render_template("activities/attendance.html", activities=activities, activity=current,
                           stages=STAGES, server_now=now, boundary=clock.next_boundary(rows, now),
                           **context)
