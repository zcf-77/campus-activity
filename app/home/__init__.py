from datetime import datetime

from flask import Blueprint, g, render_template

from app.common import clock
from app.common.access import require
from app.db import get_db
from app.registrations.student import notices, read_events


bp = Blueprint("home", __name__)


@bp.get("/home")
@require("student")
def index():
    now = clock.now()
    student = g.user["id"]
    activities = read_events(student, now)
    joined = [a for a in activities if a["active"]]
    due = sorted((a for a in joined if a["can_checkin"]), key=lambda a: a["checkin_end"])
    upcoming = [a for a in joined if a["group"] == "upcoming"]
    running = [a for a in joined if a["group"] == "running" and not a["can_checkin"]]
    focus = (due or running or upcoming or [None])[0]
    available = sorted((a for a in activities if a["can_register"]),
                       key=lambda a: (a["published_at"] or "", a["id"]), reverse=True)
    picks = available[:3]
    popular = sorted(available[3:], key=lambda a: (-a["registered_count"], a["start_at"], a["id"]))[:3]
    balance = get_db().execute("""
        SELECT COALESCE(SUM(amount),0) FROM credit_ledger WHERE student_id=?
    """, (student,)).fetchone()[0]
    today = datetime.fromisoformat(now)
    return render_template(
        "home/index.html", server_now=now, boundary=clock.next_boundary(activities, now),
        calendar_label=f"{today.month} 月 {today.day} 日　周{'一二三四五六日'[today.weekday()]}",
        offers=[a for a in activities if a["queue"].get("state") == "held"],
        supplements=get_db().execute("""SELECT COUNT(*) FROM tickets
            WHERE applicant_id=? AND state='supplement'""", (student,)).fetchone()[0],
        due=due, focus=focus, running=running,
        upcoming=[a for a in upcoming if a is not focus][:3], balance=balance,
        joined=len(joined), announcements=notices(student), picks=picks, popular=popular,
    )
