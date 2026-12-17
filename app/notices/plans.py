"""定时投递、草稿与已发送通知的管理。"""
import json
from datetime import datetime, timedelta
from uuid import uuid4

from flask import g, request
from app.auth.repository import profile
from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db, transaction
from . import bp, service, repository


def jobs():
    return [dict(r, content=json.loads(r["payload"])) for r in get_db().execute(
        """SELECT * FROM dispatch_plans WHERE owner_id=? AND state NOT IN ('sent','discarded')
           ORDER BY state='review' DESC,id DESC""", (g.user["id"],))]


def deliver(db, data, ids, scope, event):
    kind = "campus" if data["kind"] == "college" else data["kind"]
    nid = v2.notify(db, kind, data["title"], data["body"], ids, event,
                    activity_id=data.get("activity_id"), sender_id=g.user["id"], scope=scope)
    db.execute("UPDATE notifications SET pinned=?,parent_id=? WHERE id=?",
               (int(data.get("pinned", False)),data.get("parent_id"),nid))
    v2.audit(db, "notice_send", "notice", nid, {"scope": scope, "count": len(ids)})
    return nid


def check_parent(db, data, ids):
    if "parent_id" not in data:
        return ids
    parent = data["parent_id"]
    if type(parent) is not int or not 0 < parent < 2**63:
        raise BusinessError("REQ01")
    previous = repository.detail(parent)
    if previous["activity_id"] != data.get("activity_id") or previous["withdrawn_at"]:
        raise BusinessError("MSG03")
    original = {r[0] for r in db.execute("SELECT user_id FROM recipients WHERE notice_id=?", (parent,))}
    return [uid for uid in ids if uid in original]


@bp.post("/api/admin/notices/drafts")
@require("admin")
def draft():
    data = v2.payload()
    old = data.pop("draft_id", None)
    if old is not None and (type(old) is not int or not 0 < old < 2**63):
        raise BusinessError("REQ01")
    if (len(json.dumps(data, ensure_ascii=False)) > 10000
            or data.get("kind") not in ("activity","campus","college")
            or data.keys()-{"title","body","filters","kind","activity_id","scope","students","planned_at","pinned","parent_id"}
            or not isinstance(data.get("students",[]),list)
            or not isinstance(data.get("filters",{}),dict)
            or any(not isinstance(data.get(k,""),str) for k in ("title","body","kind","scope","planned_at"))):
        raise BusinessError("REQ01")
    with transaction() as db:
        def save():
            if old and not db.execute("""UPDATE dispatch_plans SET state='discarded'
                    WHERE owner_id=? AND id=? AND state IN ('draft','review')""",(g.user["id"],old)).rowcount:
                raise BusinessError("REV01")
            pid = db.execute("""INSERT INTO dispatch_plans(owner_id,payload,state)
                VALUES(?,?,'draft')""", (g.user["id"], json.dumps(data, ensure_ascii=False))).lastrowid
            return {"plan_id": pid}
        return ok(v2.once(db,"notice.draft",[old,data],save))


@bp.post("/api/admin/notices/plans/<int:id>/cancel")
@require("admin")
def cancel(id):
    with transaction() as db:
        def stop():
            row = db.execute("SELECT state FROM dispatch_plans WHERE id=? AND owner_id=?",
                             (id,g.user["id"])).fetchone()
            if not row or row[0] in ("sent","discarded"):
                raise BusinessError("RES01")
            state = "draft" if row[0]=="scheduled" else "discarded"
            db.execute("UPDATE dispatch_plans SET state=? WHERE id=?",(state,id))
            return {"state":state}
        return ok(v2.once(db,"notice.cancel",{"id":id},stop))


@bp.post("/api/admin/notices/<int:id>/<action>")
@require("admin")
def manage(id,action):
    if action not in ("withdraw","remind"):
        raise BusinessError("RES01")
    with transaction() as db:
        def apply():
            row = repository.detail(id)
            if row["withdrawn_at"]:
                raise BusinessError("MSG03")
            stamp = clock.now()
            if row["kind"]=="campus" and not v2.granted("campus_publish"):
                from app.accounts.policy import can
                if row["scope"]=="全校" or not can("college",row["scope"].split(" / ")[0]):
                    raise BusinessError("AUTH03")
            if row["activity_id"]:
                from app.activities.team import allowed
                a = db.execute("SELECT owner_id,status FROM activities WHERE id=?", (row["activity_id"],)).fetchone()
                if not a or (a[0]!=g.user["id"] and not allowed(db,row["activity_id"],g.user["id"],"notice")):
                    raise BusinessError("AUTH03")
                if action=="remind" and a[1]=="cancelled":
                    raise BusinessError("ACT10")
            if action=="withdraw":
                db.execute("UPDATE notifications SET withdrawn_at=?,pinned=0 WHERE id=?",(stamp,id))
                db.execute("UPDATE notifications SET withdrawn_at=? WHERE event_key LIKE ?",(stamp,f"nudge:{id}:%"))
                count = row["count"]
            else:
                cutoff = str(datetime.fromisoformat(stamp)-timedelta(days=1))
                ids = [r[0] for r in db.execute("""SELECT user_id FROM recipients JOIN users ON users.id=user_id
                    WHERE notice_id=? AND read_at IS NULL AND enabled=1 AND
                    (last_nudged_at IS NULL OR last_nudged_at<=?)""",(id,cutoff))]
                if not ids:
                    raise BusinessError("MSG03")
                v2.notify(db,"system","未读提醒",f"请查看《{row['title']}》",ids,
                          f"nudge:{id}:{uuid4().hex}",row["activity_id"])
                db.executemany("UPDATE recipients SET last_nudged_at=? WHERE user_id=? AND notice_id=?",
                               [(stamp,u,id) for u in ids])
                count = len(ids)
            v2.audit(db,action,"notice",id,{"count":count})
            return {"count":count}
        return ok(v2.once(db,"notice."+action,{"id":id},apply))


def scan():
    previous = g.get("user")
    try:
        with transaction() as db:
            for job in db.execute("""SELECT * FROM dispatch_plans WHERE state='scheduled'
                                      AND planned_at<=? ORDER BY id""",(clock.now(),)).fetchall():
                g.user=profile(job["owner_id"])
                data=json.loads(job["payload"])
                try:
                    if not g.user or not g.user["enabled"]:
                        raise BusinessError("AUTH03")
                    if g.user["dual"]:
                        g.user["role"]="admin"
                    service.normalize(data)
                    ids,scope=service.audience(db,data)
                    ids=check_parent(db,data,ids)
                    if not ids or json.dumps(ids)!=job["snapshot"]:
                        raise BusinessError("REV02")
                except BusinessError:
                    db.execute("UPDATE dispatch_plans SET state='review' WHERE id=?",(job["id"],))
                    v2.notify(db,"system","定时通知待复核","发送条件已变化，请重新核对接收范围。",
                              [job["owner_id"]],f"review-plan:{job['id']}")
                    continue
                nid=deliver(db,data,ids,scope,f"dispatch:{job['id']}")
                db.execute("UPDATE dispatch_plans SET state='sent',notice_id=? WHERE id=?",(nid,job["id"]))
    finally:
        g.user=previous
