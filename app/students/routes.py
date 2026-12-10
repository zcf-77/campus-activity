from functools import wraps
from flask import render_template, request, send_file

from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import payload
from . import bp, repository, service, sheet

def allowed(fn):
    @require("admin")
    @wraps(fn)
    def checked(*args, **kwargs):
        service.check_permission()
        return fn(*args, **kwargs)
    return checked


ROOT = "/api/admin/students"


def page_number():
    number = request.args.get("page", 1, type=int)
    if number < 1 or ("page" in request.args and not request.args["page"].isdecimal()):
        raise BusinessError("REQ04")
    return number


@bp.get("/admin/students")
@allowed
def page():
    if request.args.keys() - {"q", "college", "major", "class_name", "enabled", "page"}:
        raise BusinessError("REQ04")
    choices, records = repository.directory(request.args, page_number())
    return render_template("students/page.html", records=records, choices=choices,
                           filters={k: v for k, v in request.args.items() if k != "page"})


@bp.post(ROOT)
@allowed
def create():
    row = service.validate(payload())
    result = service.create([row], row)
    return ok(result, status=201 if "temporary_password" in result else 200)


@bp.get(ROOT + "/<int:id>")
@allowed
def detail(id):
    row = repository.student(id)
    tab = request.args.get("tab", "profile")
    if tab == "profile":
        return ok({**row, "pending": repository.pending(id)})
    if tab not in ("activities", "points"):
        raise BusinessError("REQ04")
    return ok(repository.history(id, tab, page_number()))


@bp.patch(ROOT + "/<int:id>")
@allowed
def edit(id):
    return ok(service.change(id, "edit", payload()))


@bp.post(ROOT + "/<int:id>/status-preview")
@allowed
def preview(id):
    return ok(service.status_preview(id, payload()))


@bp.post(ROOT + "/<int:id>/status")
@allowed
def status(id):
    return ok(service.change(id, "status", payload()))


@bp.post(ROOT + "/<int:id>/reset-password")
@allowed
def reset(id):
    return ok(service.change(id, "reset", payload()))


@bp.get(ROOT + "/template")
@allowed
def template():
    return send_file(sheet.template(), as_attachment=True, download_name="学生导入模板.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.post(ROOT + "/import-preview")
@bp.post(ROOT + "/import")
@allowed
def upload():
    file = request.files.get("file")
    if not file or len(request.files.getlist("file")) != 1 or set(request.files) - {"file"}:
        raise BusinessError("REQ01")
    token = None if request.path.endswith("preview") else request.form.get("preview_token", "")
    result = sheet.parse(file, token)
    return ok(result, status=201 if result.get("credentials") else 200)
