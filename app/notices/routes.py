from flask import render_template, request

from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import granted, payload
from . import bp, repository, service, plans


@bp.get("/admin/notices")
@require("admin")
def page():
    if request.args.keys() - {"kind", "from_date", "to_date", "activity_id", "q", "page", "compose", "notice_id"}:
        raise BusinessError("REQ04")
    activities = repository.activities()
    aid = request.args.get("activity_id")
    event = next((a for a in activities if str(a["id"]) == aid), None)
    if aid and not event:
        raise BusinessError("RES01")
    compose = request.args.get("compose") == "1"
    if compose and event and event["status"] == "cancelled":
        raise BusinessError("ACT10")
    notice = request.args.get("notice_id")
    if notice is not None:
        if compose or not notice.isascii() or not notice.isdigit() or len(notice)>19 or not 0<int(notice)<2**63:
            raise BusinessError("REQ04")
        record = repository.detail(int(notice))
        if aid and str(record["activity_id"]) != aid:
            raise BusinessError("RES01")
    jobs = [job for job in plans.jobs() if not aid or str(job["content"].get("activity_id")) == aid]
    return render_template("notices/page.html", scheduled=jobs, notice=notice, choices=activities,
                           records=repository.history(request.args),
                           filters={k: v for k, v in request.args.items() if k not in {"page", "compose", "notice_id"}},
                           event=event, compose=compose, can_publish=granted("campus_publish"),
                           can_college=granted("college") or granted("campus_publish"))


@bp.get("/api/admin/notices/<int:id>")
@require("admin")
def detail(id):
    return ok(repository.detail(id))


@bp.post("/api/admin/notices/preview")
@require("admin")
def preview():
    return ok(service.prepare(payload()))


@bp.post("/api/admin/notices")
@require("admin")
def publish():
    result, status = service.publish(payload())
    return ok(result, status=status)



@bp.post("/api/admin/notices/audience")
@require("admin")
def audience():
    return ok(service.recipients(payload()))


@bp.get("/api/admin/notices/options")
@require("admin")
def options():
    from app.accounts.policy import scopes
    from app.db import get_db
    colleges = scopes()
    rows = [r for r in get_db().execute("SELECT * FROM users WHERE (role='student' OR dual=1) AND enabled=1")
            if granted("campus_publish") or r["college"] in colleges]
    opts = {k:sorted({str(r[k]) for r in rows if r[k]}) for k in service.ORG}
    opts["college"] = sorted(set(opts["college"]) | colleges)
    return ok(opts)
