"""学生可见的活动与本人最近一次参与。不向模板传出签到码或他人记录。"""
from datetime import date, timedelta

from app.activities import scope
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES, phase
from app.db import get_db
from . import queue


def query_filters(args, statuses):
    options = dict(args)
    options["q"] = options.get("q", "").strip()
    options["location"] = options.get("location", "").strip()
    if (max(len(options["location"]), len(options["q"])) > 100
            or options.get("period", "") not in ("", "today", "tomorrow", "week", "next_week")):
        raise BusinessError("REQ04")
    options.setdefault("status", "all")
    raw_page = options.get("page", "1")
    if not raw_page.isascii() or not raw_page.isdigit() or not 1 <= len(raw_page) <= 9:
        raise BusinessError("REQ04")
    page = int(options.pop("page", "1"))
    if page < 1 or options["status"] not in statuses:
        raise BusinessError("REQ04")
    if options.get("category") and options["category"] not in CATEGORIES:
        raise BusinessError("REQ04")
    if options.get("date"):
        try:
            day = date.fromisoformat(options["date"])
            if day.isoformat() != options["date"] or day == date.max:
                raise ValueError
        except ValueError:
            raise BusinessError("REQ04") from None
    return options, page


def paginate(items, page, size=12):
    pages = max(1, (len(items) + size - 1) // size)
    page = min(page, pages)
    return dict(activities=items[(page-1)*size:page*size], page=page, pages=pages,
                total=len(items))


def read_events(student, now, *, filters=None, mine=False, event_id=None):
    where = ["a.status IN ('published','settled')"]
    params = [student, student]
    if mine or event_id is not None:
        where[0] = "(a.status IN ('published','settled') OR (a.status='cancelled' AND (r.id IS NOT NULL OR w.id IS NOT NULL)))"
    if mine:
        where.append("(r.id IS NOT NULL OR w.id IS NOT NULL)")
    if event_id is not None:
        where.append("a.id=?")
        params.append(event_id)
    filters = filters or {}
    if filters.get("q"):
        where.append("instr(a.title,?)>0")
        params.append(filters["q"])
    if filters.get("location"):
        where.append("instr(a.location,?)>0")
        params.append(filters["location"])
    if filters.get("category"):
        where.append("COALESCE(a.category,'其他活动')=?")
        params.append(filters["category"])
    if filters.get("period") or filters.get("date"):
        duration = 1
        if filters.get("period"):
            period = filters["period"]
            day = date.fromisoformat(now[:10])
            if period == "tomorrow":
                day += timedelta(days=1)
            elif period in ("week", "next_week"):
                day += timedelta(days=(7 if period == "next_week" else 0) - day.weekday())
                duration = 7
        else:
            day = date.fromisoformat(filters["date"])
        where.append("a.end_at>? AND a.start_at<?")
        params += [f"{day} 00:00:00", f"{day + timedelta(days=duration)} 00:00:00"]

    sql = """
        SELECT a.id,a.public_contact,a.wait_enabled,u.name AS owner_name,a.title,a.location,a.organizer,a.description,a.capacity,a.points,
               a.reg_start,a.reg_end,a.start_at,a.end_at,a.checkin_start,a.checkin_end,
               a.status,a.settled_at,a.published_at,a.cancel_reason,a.cover_key,
               COALESCE(a.category,'其他活动') AS category,
               r.id AS registration_id,r.registered_at,r.withdrawn_at,r.change_exit,
               c.method,c.checked_at,p.amount,p.credited_at,p.adjusted_at,
               w.id AS wait_id,
               (SELECT COUNT(*) FROM waitlist WHERE activity_id=a.id AND state='held') AS held,
               (SELECT COUNT(*) FROM registrations
                 WHERE activity_id=a.id AND withdrawn_at IS NULL) AS registered_count
          FROM activities a JOIN users u ON u.id=a.owner_id
          LEFT JOIN registrations r ON r.id=(
               SELECT MAX(id) FROM registrations WHERE activity_id=a.id AND student_id=?)
          LEFT JOIN waitlist w ON w.id=(
               SELECT MAX(id) FROM waitlist WHERE activity_id=a.id AND student_id=?)
          LEFT JOIN checkins c ON c.registration_id=r.id
          LEFT JOIN (SELECT activity_id,student_id,SUM(amount) amount,MAX(credited_at) credited_at,
                              MAX(CASE WHEN kind='adjustment' THEN credited_at END) adjusted_at
                       FROM credit_ledger GROUP BY activity_id,student_id) p
                 ON p.activity_id=a.id AND p.student_id=r.student_id
         WHERE """ + " AND ".join(where)
    sql += """
         ORDER BY (a.end_at<=?), CASE WHEN a.end_at>? THEN a.start_at END ASC,
                  a.start_at DESC, a.id
    """
    result = []
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (student,)).fetchone()
    booked = db.execute("""
        SELECT a.id,a.start_at,a.end_at,a.title FROM activities a
        JOIN registrations r ON r.activity_id=a.id WHERE r.student_id=? AND r.withdrawn_at IS NULL
        AND a.status='published' AND a.end_at>? ORDER BY a.start_at
    """, (student, now)).fetchall()
    for row in db.execute(sql, (*params, now, now)):
        a = dict(row)
        options = scope.rules(db, a["id"])
        a["eligible"] = scope.matches(options, user)
        if filters.get("eligible") and not a["eligible"]:
            continue
        a["audience"] = scope.describe(options)
        a["phase"] = phase(a, now)
        active = bool(a["registration_id"] and not a["withdrawn_at"] and a["status"] != "cancelled")
        a["active"] = active
        a["remaining"] = a["capacity"] - a["registered_count"] - a["held"]
        a["open"] = a["phase"] == "open" and a["remaining"] > 0
        a["can_register"] = a["eligible"] and a["open"] and not active
        a["can_checkin"] = bool(active and not a["checked_at"] and
                                a["checkin_start"] <= now < a["checkin_end"])
        a["can_withdraw"] = bool(active and not a["checked_at"] and now < a["start_at"]
                                 and (a["reg_start"] <= now < a["reg_end"] or a["change_exit"]))
        a["queue"] = queue.latest(db, a["id"], student) if a["wait_id"] else {}
        a["queued"] = a["queue"].get("state") in ("waiting", "held")
        a["can_wait"] = (not active and not a["queued"] and a["wait_enabled"] and a["eligible"]
                         and a["phase"] == "open" and a["remaining"] == 0)
        a["conflicts"] = []
        if a["can_register"] or a["can_wait"] or a["queued"]:
            a["conflicts"] = [item["title"] for item in booked if item["id"] != a["id"]
                              and item["start_at"] < a["end_at"] and item["end_at"] > a["start_at"]]
        if a["queued"]:
            a["group"] = "queue"
        elif not active:
            a["group"] = "cancelled"
        elif now < a["start_at"]:
            a["group"] = "upcoming"
        else:
            a["group"] = "running" if now < a["end_at"] else "ended"
        result.append(a)
    return result


def notices(student, event_id=None):
    sql = """
        SELECT n.id,n.title,n.body,n.sent_at,n.scope,r.read_at
          FROM recipients r JOIN notifications n ON n.id=r.notice_id
         WHERE r.user_id=? AND n.withdrawn_at IS NULL """
    if event_id is None:
        return get_db().execute(sql + "AND n.kind='campus' ORDER BY n.pinned DESC,n.id DESC LIMIT 3",
                                (student,)).fetchall()
    return get_db().execute(sql + "AND n.activity_id=? ORDER BY n.id DESC", (student, event_id)).fetchall()
