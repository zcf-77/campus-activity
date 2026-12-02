from flask import g, redirect, render_template, request, url_for

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.db import get_db
from . import bp, repository, service


@bp.get("/admin/activities")
@require("admin")
def list_page():
    if request.args.keys() - {"status"}:
        raise BusinessError("REQ01")
    status = request.args.get("status", "all")
    if status not in ("all", "draft", "published", "settled"):
        raise BusinessError("REQ04")
    now = clock.now()
    rows = repository.by_owner(get_db(), g.user["id"], status)
    return render_template("activities/list.html", status=status, server_now=now,
                           activities=[service.decorate(row, now) for row in rows])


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
