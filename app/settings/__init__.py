"""系统治理。全局审计仅暴露操作者与操作元数据。"""
from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, render_template, request

from app.accounts.policy import enforce
from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db, transaction

bp = Blueprint("settings", __name__)


def current(db):
    row = db.execute("SELECT term_start,term_end,demo,version FROM system_settings WHERE id=1").fetchone()
    if row and row["term_start"] and row["term_end"]:
        return dict(row)
    today = clock.now()[:10]
    year = int(today[:4])
    limits = sorted(f"{y}-{md}" for y in (year-1, year, year+1) for md in ("02-01", "09-01"))
    start = max(day for day in limits if day <= today)
    end = date.fromisoformat(min(day for day in limits if day > today)) - timedelta(days=1)
    return dict(term_start=start, term_end=str(end), demo=row["demo"] if row else 1,
                version=row["version"] if row else 0)


def audit(db):
    q = request.args.get("q", "").strip()
    day = request.args.get("date", "")
    raw = request.args.get("page", "1")
    if (len(q) > 100 or not raw.isascii() or not raw.isdecimal() or len(raw) > 9 or int(raw) < 1):
        raise BusinessError("REQ04")
    if day:
        try:
            if str(date.fromisoformat(day)) != day:
                raise ValueError
        except ValueError:
            raise BusinessError("REQ04") from None
    query = """FROM audit_logs l LEFT JOIN users u ON u.id=l.actor_id
               WHERE instr(coalesce(u.name,'系统')||' '||l.action||' '||l.target_type||' '||l.target_id,?)>0
                 AND l.created_at LIKE ?"""
    params = (q, day+"%")
    count = db.execute("SELECT COUNT(*) " + query, params).fetchone()[0]
    pages = max(1, (count+19)//20)
    page = min(pages, int(raw))
    records = db.execute("""SELECT l.id,l.actor_id,coalesce(u.name,'系统') AS actor,l.action,
                          l.target_type,l.target_id,l.outcome,l.created_at """ + query +
                         " ORDER BY l.id DESC LIMIT 20 OFFSET ?", (*params, (page-1)*20))
    return dict(records=[dict(row) for row in records], page=page, pages=pages, total=count, q=q, day=day)


def jobs(db):
    return [dict(row) for row in db.execute("""
        SELECT id,run_at,state,attempts,lease_until,
               CASE WHEN state='failed' OR (state='running' AND lease_until<=?) THEN 1 ELSE 0 END can_retry
          FROM jobs WHERE event_key='reminder-scan'""", (clock.now(),))]


@bp.get("/admin/settings")
@require("admin")
def index():
    enforce("system")
    tab = request.args.get("tab", "audit")
    if tab not in ("audit", "settings", "jobs"):
        raise BusinessError("REQ04")
    db = get_db()
    return render_template("settings/index.html", tab=tab, config_data=current(db),
                           jobs=jobs(db), **(audit(db) if tab == "audit" else {}))


@bp.get("/api/admin/audit")
@require("admin")
def records():
    enforce("system")
    return ok(audit(get_db()))


@bp.get("/api/admin/jobs")
@require("admin")
def tasks():
    enforce("system")
    return ok({"jobs": jobs(get_db())})


@bp.patch("/api/admin/settings")
@require("admin")
def update():
    data = request.get_json()
    with transaction() as db:
        enforce("system")

        def save():
            if data.keys() != {"version", "term_start", "term_end", "demo"}:
                raise BusinessError("REQ01")
            if type(data["version"]) != int or type(data["demo"]) != bool:
                raise BusinessError("REQ01")
            if current(db)["version"] != data["version"]:
                raise BusinessError("REV01")
            try:
                start, end = (date.fromisoformat(data[key]) for key in ("term_start", "term_end"))
                if str(start) != data["term_start"] or str(end) != data["term_end"] or start >= end:
                    raise ValueError
            except (TypeError, ValueError):
                raise BusinessError("REQ04", {"term_end":"结束日期须晚于开始日期"}) from None
            db.execute("""INSERT INTO system_settings(id,term_start,term_end,demo,version)
                          VALUES(1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                          term_start=excluded.term_start,term_end=excluded.term_end,
                          demo=excluded.demo,version=excluded.version""",
                       (str(start), str(end), data["demo"], data["version"]+1))
            v2.audit(db, "settings.update", "settings", 1, data)
            return {"version": data["version"]+1}
        return ok(v2.once(db, "settings.update", data, save))


@bp.post("/api/admin/jobs/<int:id>/retry")
@require("admin")
def retry(id):
    from app.inbox.reminders import scan
    if request.get_json():
        raise BusinessError("REQ01")
    with transaction() as db:
        enforce("system")

        def claim():
            now = clock.now()
            lease = str(datetime.fromisoformat(now) + timedelta(seconds=120))
            result = db.execute("""UPDATE jobs SET state='running',lease_until=?,attempts=attempts+1
                WHERE event_key='reminder-scan' AND id=? AND
                (state='failed' OR (state='running' AND lease_until<=?))""", (lease, id, now))
            if not result.rowcount:
                raise BusinessError("REV01")
            v2.audit(db, "job.retry", "job", id)
            return {"id":id, "lease":lease}
        job = v2.once(db, "job.retry", {"id":id}, claim)
    if not job.get("lease"):
        return ok({"id":id, "replayed":True})
    try:
        scan()
    except Exception:
        current_app.logger.exception("后台任务重试失败")
        with transaction() as db:
            db.execute("""UPDATE jobs SET state='failed',lease_until=NULL,last_error='任务执行异常'
                          WHERE id=? AND state='running' AND lease_until=?""", (id, job["lease"]))
            db.execute("""INSERT INTO audit_logs(actor_id,action,target_type,target_id,outcome,summary,created_at)
                          VALUES(NULL,'job.failed','job',?,'failed','{}',?)""", (str(id),clock.now()))
        raise BusinessError("SYS01") from None
    with transaction() as db:
        db.execute("""UPDATE jobs SET state='done',lease_until=NULL,last_error=NULL
                      WHERE id=? AND state='running' AND lease_until=?""", (id, job["lease"]))
        v2.audit(db, "job.done", "job", id)
    return ok({"id":id})
