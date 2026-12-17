import secrets
from pathlib import Path
from datetime import date, datetime, timedelta

from flask import current_app, g, redirect, render_template, request, send_from_directory, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import CATEGORIES, payload
from app.db import get_db
from . import bp, repository, service, team


STAGES = {
    "all": "全部", "draft": "草稿", "published": "已发布", "waiting": "待报名",
    "open": "报名中", "closed": "报名截止", "running": "进行中",
    "pending": "待结算", "settled": "已结算", "cancelled": "已取消",
}


def _positive(name, default=1):
    raw = request.args.get(name, str(default))
    if not raw.isascii() or not raw.isdigit() or not 0 < len(raw) <= 19 or not 0 < int(raw) < 2**63:
        raise BusinessError("REQ04")
    return int(raw)


def _date(name="date"):
    raw = request.args.get(name, "")
    if raw:
        try:
            if date.fromisoformat(raw).isoformat() != raw:
                raise ValueError
        except ValueError:
            raise BusinessError("REQ04") from None
    return raw


def _paginate(rows):
    pages = max(1, (len(rows) + 19) // 20)
    page = min(_positive("page"), pages)
    return dict(page=page, pages=pages, total=len(rows), items=rows[20*(page-1):20*page])


def _all(now):
    rows = repository.by_owner(get_db(), g.user["id"], "all")
    return [service.decorate(row, now) for row in rows]


def _public(row):
    return row["status"] in ("published", "settled")


def _overlaps(row, day):
    return bool(row["start_at"] and row["end_at"]
                and row["start_at"][:10] <= day and row["end_at"] > day + " 00:00:00")


@bp.get("/admin")
@require("admin")
def dashboard():
    if request.args:
        raise BusinessError("REQ01")
    now = clock.now()
    stamp = datetime.fromisoformat(now)
    soon = (stamp + timedelta(minutes=30)).isoformat(" ")
    rows = _all(now)
    visible = [a for a in rows if _public(a)]
    ordered = sorted(visible, key=lambda a: a["start_at"])
    pending = sorted((a for a in ordered if a["can_settle"]), key=lambda a: a["end_at"])
    blocked = [a for a in ordered if a["makeups"]]
    waiting = [a for a in ordered if a["blocked"] and not a["makeups"]]
    tasks = []
    boundaries = [str(stamp.date() + timedelta(days=1)) + " 00:00:00"]
    for a in ordered:
        if a["checking"] or now < a["checkin_start"] <= soon:
            tasks.append((a, "签到中" if a["checking"] else "即将签到", "签到管理",
                          f"/admin/attendance?activity_id={a['id']}"))
        elif a["checkin_start"] > soon:
            boundaries.append(str(datetime.fromisoformat(a["checkin_start"]) - timedelta(minutes=30)))
        if a["stage"] == "open" and not a["remaining"]:
            tasks.append((a, "已满员", "查看名单", f"/admin/activities/{a['id']}?tab=roster"))
    tasks.extend((a, "补签待处理", "核对申请",
                  f"/admin/reviews?activity_id={a['id']}&kind=makeup&state=open") for a in blocked)
    tasks.extend((a, "待结算", "去结算", f"/admin/settlements?activity_id={a['id']}")
                 for a in pending)
    tasks.extend((a, "草稿", "继续编辑", f"/admin/activities/{a['id']}/edit")
                 for a in rows if a["status"] == "draft")
    next_change = clock.next_boundary(rows, now)
    if next_change:
        boundaries.append(next_change)
    metrics = [
        ("已发布活动", len(visible), "/admin/activities?status=published"),
        ("报名总人次", sum(a["registered_count"] for a in visible), "/admin/attendance?scope=mine"),
        ("今日活动", sum(_overlaps(a, now[:10]) for a in visible),
         "/admin/activities?status=published&date=" + now[:10]),
        ("可结算", len(pending), "/admin/settlements?status=pending&gate=ready"),
    ]
    db = get_db()
    reviews = db.execute("""SELECT count(*) FROM dispatch_plans
        WHERE owner_id=? AND state='review'""", (g.user["id"],)).fetchone()[0]
    assignments = db.execute("""
        SELECT count(*) FROM tickets t LEFT JOIN activities a ON a.id=t.activity_id
        WHERE coalesce(t.assignee_id,a.owner_id)=? AND t.state='pending'
    """, (g.user["id"],)).fetchone()[0]
    unique_people = db.execute("""
        SELECT count(DISTINCT r.student_id) FROM registrations r JOIN activities a ON a.id=r.activity_id
        WHERE a.owner_id=? AND a.status IN ('published','settled') AND r.withdrawn_at IS NULL
    """, (g.user["id"],)).fetchone()[0]
    incoming = db.execute("""
        SELECT t.id,a.id activity_id,a.title,u.name,t.expires_at,t.reason,a.start_at,
               (SELECT count(*) FROM registrations r WHERE r.activity_id=a.id AND r.withdrawn_at IS NULL) enrolled,
               (SELECT count(*) FROM tickets x WHERE x.activity_id=a.id AND x.state IN ('pending','supplement')) unhandled FROM transfers t
        JOIN activities a ON a.id=t.activity_id JOIN users u ON t.sender_id=u.id
        WHERE a.status IN ('published','draft') AND t.receiver_id=? AND t.state='pending' AND t.expires_at>? ORDER BY t.expires_at
    """, (g.user["id"], now)).fetchall()
    return render_template("activities/dashboard.html", assignments=assignments, unique_people=unique_people, incoming=incoming,
                           review_plans=reviews, blocked_count=len(blocked), waiting_count=len(waiting),
                           boards=team.boards(db, g.user["id"]), team_tasks=team.TASKS, empty=not rows, server_now=now, boundary=min(boundaries),
                           tasks=tasks, metrics=metrics, recent=[a for a in ordered if a["end_at"] > now][:5])


@bp.get("/admin/activities")
@require("admin")
def list_page():
    args = request.args
    if args.keys() - {"status", "category", "q", "date", "full", "checking", "page"}:
        raise BusinessError("REQ01")
    status, category, day = args.get("status", "all"), args.get("category", ""), _date()
    query = args.get("q", "").strip().casefold()
    if status not in STAGES or (category and category not in CATEGORIES) or len(query) > 100:
        raise BusinessError("REQ04")
    if any(args.get(flag, "0") not in ("0", "1") for flag in ("checking", "full")):
        raise BusinessError("REQ04")
    now = clock.now()
    rows = _all(now)
    filtered = [
        a for a in rows if (status == "all" or status == a["stage"] or status == "published" and _public(a))
        and (not category or a["category"] == category) and query in a["title"].casefold()
        and (not day or _overlaps(a, day))
        and (args.get("full") != "1" or a["stage"] == "open" and not a["remaining"])
        and (args.get("checking") != "1" or a["checking"])
    ]
    return render_template("activities/list.html", status=status, stages=STAGES, categories=CATEGORIES,
                           server_now=now, boundary=clock.next_boundary(rows, now), **_paginate(filtered))


@bp.get("/admin/activities/new")
@require("admin")
def new():
    if request.args:
        raise BusinessError("REQ01")
    return _form({"id": None, "schedule_mode": {
        "immediate": True, "lead_minutes": 120, "offset_minutes": 0, "duration_minutes": 30,
    }})


@bp.get("/admin/activities/<int:id>/edit")
@require("admin")
def edit(id):
    if request.args:
        raise BusinessError("REQ01")
    return _form(service.form_values(g.user["id"], id))


def _form(activity, error=None):
    try:
        mode = service.mode_of(activity.get("schedule_mode", {}))
    except BusinessError:
        if not error:
            raise
        mode = {}
    return render_template(
        "activities/form.html", activity=activity, server_now=clock.now(), mode=mode,
        colleges=get_db().execute("SELECT name FROM units WHERE kind='college' AND enabled=1 ORDER BY name").fetchall(),
        scope_locked=activity.get("id") and (activity.get("status") == "published" and
            ("title" in activity.get("locked", ()) or get_db().execute("SELECT 1 FROM waitlist WHERE activity_id=?",
                (activity["id"],)).fetchone())),
        categories=CATEGORIES, request_key=secrets.token_urlsafe(24),
        errors=error.errors if error else {}, message=error.message if error else "",
        code=error.code if error else "",
    ), error.status if error else 200


def _cover_file():
    if request.args or request.files.keys() - {"cover"} or len(request.files.getlist("cover")) > 1:
        raise BusinessError("REQ01")
    return request.files.get("cover")


@bp.post("/api/admin/activities/preview")
@require("admin")
def preview():
    form = dict(payload()) if request.is_json else request.form.to_dict()
    raw = form.pop("activity_id", None)
    if raw is not None and (not str(raw).isascii() or not str(raw).isdigit()
                            or len(str(raw)) > 19 or not 0 < int(raw) < 2**63):
        raise BusinessError("REQ01")
    return ok(service.preview(g.user["id"], int(raw) if raw is not None else None,
                              form, _cover_file()))


@bp.get("/api/activities/<int:id>/cover")
def cover(id):
    if not g.user:
        raise BusinessError("AUTH01")
    db = get_db()
    a = db.execute("SELECT owner_id, status, cover_key FROM activities WHERE id=?", (id,)).fetchone()
    if not a or not a["cover_key"] or request.args:
        raise BusinessError("RES01")
    if g.user["role"] == "admin":
        if g.user["id"] != a["owner_id"]:
            raise BusinessError("RES01")
    elif a["status"] == "draft" or (a["status"] == "cancelled" and not db.execute(
            """SELECT 1 FROM registrations WHERE activity_id=? AND student_id=?
           UNION ALL SELECT 1 FROM waitlist WHERE activity_id=? AND student_id=?""",
        (id, g.user["id"], id, g.user["id"])
    ).fetchone()):
        raise BusinessError("RES01")
    return send_from_directory(Path(current_app.config["MEDIA_ROOT"]), a["cover_key"])


def _save(activity_id=None):
    form = request.form.to_dict()
    try:
        saved_id = service.save(g.user["id"], activity_id, form, _cover_file())
    except BusinessError as error:
        if error.status != 422:
            raise
        values = service.form_values(g.user["id"], activity_id) if activity_id else {}
        return _form({**values, **form, "id": activity_id}, error)
    return redirect(url_for("activities.detail", id=saved_id), code=303)


@bp.post("/admin/activities")
@require("admin")
def create():
    return _save()


@bp.post("/admin/activities/<int:id>")
@require("admin")
def update(id):
    return _save(id)


def _roster(db, activity_id):
    state = request.args.get("state", "active")
    query = request.args.get("q", "").strip().casefold()
    if state not in ("active", "absent", "present", "withdrawn") or len(query) > 100:
        raise BusinessError("REQ04")
    return dict(state=state, **_paginate(repository.members(db, activity_id, state, query)))


@bp.get("/admin/activities/<int:id>")
@require("admin")
def detail(id):
    if request.args.keys() - {"tab", "q", "state", "page"}:
        raise BusinessError("REQ01")
    tab = request.args.get("tab", "roster" if "page" in request.args else "info")
    if tab not in ("info", "roster", "attendance", "notices", "logs", "team"):
        raise BusinessError("REQ04")
    db = get_db()
    now = clock.now()
    activity = service.decorate(repository.owned(db, id, g.user["id"]), now)
    if activity["status"] == "settled":
        activity["credits"] = repository.credit_summary(db, id)
    context = {}
    if tab in ("roster", "attendance"):
        context.update(_roster(db, id))
    elif tab == "notices":
        context["notices"] = repository.notices(db, id)
    elif tab == "team":
        context.update(team.team_info(db, id, g.user["id"]))
    elif tab == "logs":
        context["history"] = repository.history(db, id)
    return render_template("activities/detail.html", activity=activity, tab=tab, stages=STAGES,
                           server_now=now, **context)


@bp.post("/api/admin/activities/<int:id>/cancel-preview")
@require("admin")
def cancel_preview(id):
    if request.args:
        raise BusinessError("REQ01")
    return ok(service.cancel(g.user["id"], id, payload(), False))


@bp.post("/api/admin/activities/<int:id>/cancel")
@require("admin")
def cancel(id):
    if request.args:
        raise BusinessError("REQ01")
    return ok(service.cancel(g.user["id"], id, payload(), True))


@bp.delete("/api/admin/activities/<int:id>")
@require("admin")
def delete(id):
    if request.args:
        raise BusinessError("REQ01")
    return ok(service.delete_draft(g.user["id"], id, payload()))
