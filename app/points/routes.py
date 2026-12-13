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
    from app.checkins.exports import dates
    from app.common.v2 import CATEGORIES
    from app.registrations.student import paginate
    args = request.args
    page = args.get("page", 1, type=int)
    category = args.get("category")
    if (args.keys() - {"category", "page", "from_date", "to_date"}
            or page < 1 or (category and category not in CATEGORIES)
            or ("page" in args and not args["page"].isdecimal())):
        raise BusinessError("REQ04")
    start, end = dates(args)
    records, total = service.mine(g.user["id"])
    now = clock.now()
    year = int(now[:4])
    cutoff = max(day for y in (year-1, year) for day in (f"{y}-02-01", f"{y}-09-01") if day <= now)
    term = get_db().execute("SELECT term_start,term_end FROM system_settings WHERE id=1").fetchone()
    term_start, term_end = tuple(term) if term and all(term) else (cutoff, now[:10])
    semester = sum(r["amount"] for r in records if term_start <= r["credited_at"][:10] <= term_end)
    from app.checkins.requests import deadline, outstanding
    balances = {}
    for row in records:
        aid = row["activity_id"]
        balances[aid] = balances.get(aid, 0) + row["amount"]
    hits = [r for r in records if (not category or r["category"] == category)
            and start <= r["credited_at"][:10] <= end]
    result = paginate(hits, page, 20)
    for row in result["activities"]:
        row["due_at"] = deadline(row["credited_at"], 7)
        row["submitted"] = bool(outstanding(get_db(), row["registration_id"], "appeal"))
    return render_template("points/mine.html", records=result["activities"], total=total, has_history=bool(records),
                           semester=semester, term_start=term_start, term_end=term_end,
                           earned_count=sum(v > 0 for v in balances.values()), server_now=now,
                           page=result["page"], pages=result["pages"])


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
