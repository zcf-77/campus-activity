from datetime import datetime, timedelta

from flask import g, request

from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db, transaction
from . import bp, repository


TASKS = {"roster": "查看报名名单", "checkin": "现场签到管理", "notice": "编辑活动通知"}


def allowed(db, aid, uid, task):
    return bool(db.execute("""
        SELECT 1 FROM collaborators c JOIN activities a ON a.id=c.activity_id
         WHERE c.activity_id=? AND c.user_id=? AND c.task=? AND c.expires_at>?
           AND a.status='published'""", (aid, uid, task, clock.now())).fetchone())


def boards(db, uid):
    return db.execute("""
        SELECT a.id,a.title,c.task,c.expires_at FROM collaborators c
        JOIN activities a ON a.id=c.activity_id
        WHERE c.user_id=? AND c.expires_at>? AND a.status='published' ORDER BY c.expires_at
    """, (uid, clock.now())).fetchall()


def candidates(db, owner):
    return db.execute("""SELECT id,name,account FROM users WHERE enabled=1
                          AND role='admin' AND id<>? ORDER BY name,id""", (owner,)).fetchall()


def team_info(db, aid, uid):
    return dict(candidates=candidates(db, uid), tasks=TASKS,
                team=db.execute("""SELECT c.*,u.name FROM collaborators c JOIN users u ON u.id=c.user_id
                                   WHERE activity_id=? AND expires_at>?""", (aid, clock.now())).fetchall(),
                pending=db.execute("""SELECT t.*,u.name FROM transfers t JOIN users u ON u.id=t.receiver_id
                                      WHERE t.activity_id=? AND t.state='pending' AND expires_at>?""",
                                   (aid, clock.now())).fetchone())


def check_target(db, owner, uid):
    if type(uid) is not int or uid not in {u["id"] for u in candidates(db, owner)}:
        raise BusinessError("REQ01")


def editable(db, aid):
    activity = repository.owned(db, aid, g.user["id"])
    if activity["status"] not in ("draft", "published"):
        raise BusinessError("ACT11")
    return activity


@bp.post("/api/admin/activities/<int:id>/collaborators")
@bp.delete("/api/admin/activities/<int:id>/collaborators/<int:uid>")
@require("admin")
def assign(id, uid=None):
    data = v2.payload()
    target = uid or data.get("user_id")
    with transaction() as db:
        a = editable(db, id)
        if a["status"] != "published" or type(target) is not int or not 0 < target < 2**63:
            raise BusinessError("REQ01")

        def save():
            if uid is not None:
                db.execute("DELETE FROM collaborators WHERE activity_id=? AND user_id=?", (id, uid))
            else:
                check_target(db, g.user["id"], target)
                task = data.get("task")
                if not isinstance(task, str) or task not in TASKS:
                    raise BusinessError("REQ01")
                until = str(datetime.fromisoformat(a["end_at"])+timedelta(hours=24))
                if until <= clock.now():
                    raise BusinessError("ACT11")
                db.execute("INSERT OR REPLACE INTO collaborators VALUES(?,?,?,?)",
                           (id, target, task, until))
            v2.audit(db, "收回协作" if uid else "委派协作", "activity", id, data)
            return {"activity_id": id}
        return ok(v2.once(db, "team", data, save))


@bp.post("/api/admin/activities/<int:id>/transfers")
@require("admin")
def transfer(id):
    data = v2.payload()
    uid, reason = data.get("receiver_id"), data.get("reason")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 300:
        raise BusinessError("REQ01")
    with transaction() as db:
        a = editable(db, id)
        check_target(db, g.user["id"], uid)

        def create():
            stamp = clock.now()
            db.execute("""UPDATE transfers SET state='expired',closed_at=?
                        WHERE activity_id=? AND state='pending' AND expires_at<=?""", (stamp, id, stamp))
            if db.execute("SELECT 1 FROM transfers WHERE activity_id=? AND state='pending'", (id,)).fetchone():
                raise BusinessError("REV01")
            until = str(datetime.fromisoformat(stamp) + timedelta(days=2))
            tid = db.execute("""INSERT INTO transfers(activity_id,sender_id,receiver_id,reason,created_at,expires_at)
                                VALUES(?,?,?,?,?,?)""", (id, g.user["id"], uid, reason.strip(), stamp, until)).lastrowid
            v2.audit(db, "发起交接", "activity", id, {"receiver_id": uid})
            v2.notify(db, "system", "待接手活动", f"请在工作台处理《{a['title']}》的交接请求。",
                      [uid], f"transfer:{tid}")
            return {"transfer_id": tid}
        return ok(v2.once(db, "transfer", data, create))


@bp.post("/api/admin/transfers/<int:id>/decision")
@require("admin")
def decide(id):
    data = v2.payload()
    decision = data.get("action")
    if decision not in ("accept", "reject", "withdraw"):
        raise BusinessError("REQ01")
    with transaction() as db:
        row = db.execute("SELECT * FROM transfers WHERE id=?", (id,)).fetchone()
        if not row or row["sender_id" if decision == "withdraw" else "receiver_id"] != g.user["id"]:
            raise BusinessError("RES01")
        aid, owner, receiver = row["activity_id"], row["sender_id"], row["receiver_id"]

        def commit():
            stamp = clock.now()
            if row["state"] != "pending" or row["expires_at"] <= stamp:
                raise BusinessError("REV01")
            a = repository.owned(db, aid, owner)
            if decision == "accept":
                if a["status"] not in ("draft", "published"):
                    raise BusinessError("ACT11")
                check_target(db, owner, receiver)
                db.execute("UPDATE activities SET owner_id=?,version=version+1 WHERE id=?", (receiver, aid))
                db.execute("""UPDATE tickets SET assignee_id=?,version=version+1 WHERE activity_id=?
                            AND state IN ('pending','supplement') AND assignee_id=?""", (receiver, aid, owner))
                db.execute("DELETE FROM collaborators WHERE activity_id=?", (aid,))
            db.execute("UPDATE transfers SET state=?,closed_at=?,version=version+1 WHERE id=?", (decision, stamp, id))
            label = {"accept":"已接手","reject":"拒绝接手","withdraw":"撤回交接"}[decision]
            v2.audit(db, label, "activity", aid, {"from": owner, "to": receiver})
            v2.notify(db, "system", "活动交接结果", f"《{a['title']}》{label}。",
                      [receiver if decision=="withdraw" else owner], f"transfer-result:{id}")
            return {"activity_id": aid}
        return ok(v2.once(db, "decision", data, commit))
