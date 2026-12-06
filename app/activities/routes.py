from datetime import date, datetime, timedelta

from flask import g, redirect, render_template, request, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES
from app.db import get_db
from . import bp, repository, service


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
    tasks.extend((a, "待结算", "去结算", f"/admin/settlements?activity_id={a['id']}")
                 for a in pending)
    tasks.extend((a, "草稿", "继续编辑", f"/admin/activities/{a['id']}/edit")
                 for a in rows if a["status"] == "draft")
    next_change = clock.next_boundary(rows, now)
    if next_change:
        boundaries.append(next_change)
    metrics = [
        ("已发布活动", len(visible), "/admin/activities?status=published"),
        ("报名总人次", sum(a["registered_count"] for a in visible), "/admin/attendance"),
        ("今日活动", sum(_overlaps(a, now[:10]) for a in visible),
         "/admin/activities?status=published&date=" + now[:10]),
        ("待结算", len(pending), "/admin/settlements?status=pending"),
    ]
    return render_template("activities/dashboard.html", server_now=now, boundary=min(boundaries),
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
    return _form({"id": None})


@bp.get("/admin/activities/<int:id>/edit")
@require("admin")
def edit(id):
    if request.args:
        raise BusinessError("REQ01")
    return _form(service.form_values(g.user["id"], id))


def _form(activity, error=None):
    return render_template(
        "activities/form.html", activity=activity, server_now=clock.now(),
        errors=error.errors if error else {}, message=error.message if error else "",
        code=error.code if error else "",
    ), error.status if error else 200


def _save(activity_id=None):
    if request.args or request.form.keys() - {*service.FIELDS, "action", "csrf_token"}:
        raise BusinessError("REQ01")
    form = request.form.to_dict()
    try:
        saved_id = service.save(g.user["id"], activity_id, form)
    except BusinessError as error:
        if error.status != 422:
            raise
        return _form({**form, "id": activity_id}, error)
    return redirect(url_for("activities.detail", id=saved_id), code=303)


@bp.post("/admin/activities")
@require("admin")
def create():
    return _save()


@bp.post("/admin/activities/<int:id>")
@require("admin")
def update(id):
    return _save(id)


@bp.get("/admin/activities/<int:id>")
@require("admin")
def detail(id):
    from app.registrations.repository import roster

    if request.args.keys() - {"page"}:
        raise BusinessError("REQ01")
    value = request.args.get("page", "1")
    if not value.isascii() or not value.isdigit() or len(value) > 18 or int(value) < 1:
        raise BusinessError("REQ04")
    page = int(value)
    db = get_db()
    now = clock.now()
    activity = service.decorate(repository.owned(db, id, g.user["id"]), now)
    pages = max(1, (activity["registered_count"] + 19) // 20)
    members = roster(db, id, page) if page <= pages else []
    return render_template("activities/detail.html", activity=activity, members=members,
                           page=page, pages=pages, server_now=now)
