from flask import g, render_template, request

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.db import get_db
from app.checkins.access import venue
from . import bp, repository, service
from .routes import STAGES, _all, _date, _overlaps, _paginate, _positive, _public, _roster


@bp.get("/admin/attendance")
@require("admin")
def attendance():
    args = request.args
    if args.keys() - {"activity_id", "title", "q", "state", "date", "page", "scope"}:
        raise BusinessError("REQ01")
    if args.get("scope","all") not in ("all","mine"):
        raise BusinessError("REQ04")
    now = clock.now()
    title, day = args.get("title", "").strip().casefold(), _date()
    if len(title) > 100:
        raise BusinessError("REQ04")
    rows = _all(now)
    db = get_db()
    uid = g.user["id"]
    delegated = db.execute("""SELECT DISTINCT c.activity_id FROM collaborators c
        JOIN activities a ON a.id=c.activity_id WHERE c.user_id=? AND c.expires_at>?
        AND c.task IN ('roster','checkin') AND a.owner_id<>? AND a.status='published'""",
        (uid, now, uid))
    if args.get("scope") != "mine":
        rows.extend(service.decorate(venue(db, r[0], uid), now) for r in delegated)
    activities = [a for a in rows if _public(a)]
    current = None
    if args.get("activity_id"):
        number = _positive("activity_id")
        current = service.decorate(venue(db, number, uid), now)
        if current["status"] == "draft":
            raise BusinessError("ACT11")
        context = _roster(db, number)
        if current["status"] == "settled":
            current["credits"] = repository.credit_summary(db, number)
        context["queue"] = db.execute("""SELECT u.name, coalesce(u.student_no,u.account) AS number,
                w.state,w.held_until FROM waitlist w JOIN users u ON w.student_id=u.id
                WHERE w.activity_id=? AND w.state IN ('waiting','held')
                ORDER BY w.joined_at,w.id""", (number,)).fetchall()
    else:
        matches = [a for a in activities if title in a["title"].casefold()
                   and (not day or _overlaps(a, day))]
        context = _paginate(matches)
        context["registrations"] = sum(a["registered_count"] for a in matches)
    return render_template("activities/attendance.html", activities=activities, activity=current,
                           stages=STAGES, server_now=now, boundary=clock.next_boundary(rows, now),
                           **context)
