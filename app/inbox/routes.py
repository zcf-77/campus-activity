from flask import render_template, request

from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import payload
from . import bp, repository

ROOT = "/api/me/messages"


@bp.get("/me/messages")
@require("student")
def page():
    return render_inbox()


@bp.get("/admin/messages")
@require("admin")
def admin_page():
    return render_inbox()


def render_inbox():
    selected = request.args.get("notice_id", type=int)
    if "notice_id" in request.args:
        if not selected or not 0 < selected < 2**63:
            raise BusinessError("REQ04")
        repository.detail(selected)
    return render_template("inbox/page.html", records=repository.messages(request.args), selected=selected,
                           kinds=repository.KINDS, kind=request.args.get("kind", ""),
                           unread=request.args.get("unread", "0"))


@bp.get(ROOT)
def messages():
    return ok(repository.messages(request.args))


@bp.get(ROOT + "/<int:id>")
def message(id):
    return ok(repository.detail(id))


@bp.post(ROOT + "/<int:id>/read")
def read(id):
    if payload():
        raise BusinessError("REQ01")
    return ok(repository.mark(id))


@bp.post(ROOT + "/read-all")
def read_all():
    data = payload()
    if "through_id" not in data or data.keys() - {"through_id","kind"}:
        raise BusinessError("REQ01")
    return ok(repository.mark_all(data["through_id"], data.get("kind","")))
