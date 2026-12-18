from datetime import datetime

from flask import g,render_template,request
from app.common.clock import now
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import audit,notify,once
from app.db import get_db,transaction
from .policy import enforce
from . import bp

CAPS={"college":"学院管理","school":"校级管理","campus_publish":"校园公告","student_manage":"全校档案","system":"系统管理"}


def grant(db,uid,data):
    cap=data.get("capability")
    scope=data.get("scope","") if cap=="college" else ""
    until=data.get("valid_to") or None
    if until:
        try:
            until=datetime.fromisoformat(until).isoformat(" ")
            if until<=now() or len(until)!=19:
                raise ValueError
        except (TypeError,ValueError):
            raise BusinessError("USR01")
    if uid==g.user["id"] or not db.execute("SELECT 1 FROM users WHERE id=? AND role='admin' AND enabled=1",(uid,)).fetchone():
        raise BusinessError("AUTH03")
    if not isinstance(cap,str) or cap not in CAPS or (cap=="college" and not isinstance(scope,str)):
        raise BusinessError("USR01")
    if cap=="college" and not db.execute("SELECT 1 FROM units WHERE name=? AND kind='college' AND enabled=1",(scope,)).fetchone():
        raise BusinessError("USR01",{"scope":"请选择已启用的学院"})
    if db.execute("""SELECT 1 FROM grants WHERE user_id=? AND capability=? AND scope=? AND revoked_at IS NULL
                   AND (valid_to IS NULL OR valid_to>?)""",(uid,cap,scope,now())).fetchone():
        raise BusinessError("REV01")
    if db.execute("SELECT 1 FROM admin_grants WHERE admin_id=? AND permission=?",(uid,cap)).fetchone():
        raise BusinessError("REV01")
    gid=db.execute("INSERT INTO grants(user_id,capability,scope,valid_from,valid_to,granted_by) VALUES(?,?,?,?,?,?)",
                   (uid,cap,scope,now(),until,g.user["id"])).lastrowid
    audit(db,"grant","user",uid,dict(capability=cap,scope=scope))
    notify(db,"system","权限已开通",CAPS[cap]+" "+scope,[uid],f"grant:{gid}")
    return {"id":gid}


def admins():
    enforce("system")
    db=get_db()
    users=[dict(r) for r in db.execute("SELECT id,name,account,department,enabled,version FROM users WHERE role='admin'")]
    for u in users:
        u["permissions"]=[dict(r) for r in db.execute("""SELECT id,capability,scope,valid_to FROM grants
           WHERE user_id=? AND revoked_at IS NULL AND (valid_to IS NULL OR valid_to>?)
           UNION ALL SELECT -rowid,permission,'',NULL FROM admin_grants WHERE admin_id=?""",(u["id"],now(),u["id"]))]
    return users


@bp.get("/admin/admins")
def page_admins():
    return render_template("accounts/admins.html",rows=admins(),caps=CAPS,
                           colleges=get_db().execute("SELECT name FROM units WHERE kind='college' AND enabled=1"))


@bp.get("/api/admin/admins")
def api_admins():
    return ok({"items":admins()})


@bp.post("/api/admin/grants")
def authorize():
    data=request.get_json()
    uid=data.get("user_id")
    if type(uid)!=int or not 0<uid<2**63:
        raise BusinessError("REQ01")
    with transaction() as db:
        enforce("system")
        return ok(once(db,"grant",data,lambda:grant(db,uid,data)))


def protect_system(db, uid):
    if db.execute("""SELECT 1 FROM grants WHERE user_id=? AND capability='system'
                   AND revoked_at IS NULL AND valid_to IS NULL""",(uid,)).fetchone() and not db.execute(
            """SELECT 1 FROM grants g JOIN users u ON u.id=g.user_id WHERE g.user_id<>?
               AND u.enabled=1 AND g.capability='system' AND g.valid_from<=?
               AND g.revoked_at IS NULL AND g.valid_to IS NULL""",(uid,now())).fetchone():
        raise BusinessError("REV01",{"owner":"请至少保留一名长期系统管理员"})


@bp.delete("/api/admin/grants/legacy/<int:id>")
def legacy(id):
    with transaction() as db:
        enforce("system")
        row=db.execute("SELECT * FROM admin_grants WHERE rowid=?",(id,)).fetchone()
        if not row or row["admin_id"]==g.user["id"]:
            raise BusinessError("AUTH03")
        db.execute("DELETE FROM admin_grants WHERE rowid=?",(id,))
        audit(db,"revoke","user",row["admin_id"],{"capability":row["permission"]})
        return ok({"id":id})


@bp.delete("/api/admin/grants/<int:id>")
def revoke(id):
    with transaction() as db:
        enforce("system")
        row=db.execute("SELECT * FROM grants WHERE id=? AND revoked_at IS NULL",(id,)).fetchone()
        if not row or row["user_id"]==g.user["id"]:
            raise BusinessError("AUTH03")
        if row["capability"]=="system":
            protect_system(db,row["user_id"])
            db.execute("""UPDATE tickets SET assignee_id=NULL,version=version+1 WHERE assignee_id=?
                          AND kind IN ('recovery','permission') AND state IN ('pending','supplement')""",(row["user_id"],))
        db.execute("UPDATE grants SET revoked_at=? WHERE id=?",(now(),id))
        from .reviews import reassign_invalid
        reassign_invalid(db)
        audit(db,"revoke","user",row["user_id"],{"grant":id})
        return ok({"id":id})


@bp.post("/api/admin/admins/<int:id>/status")
def status(id):
    data=request.get_json()
    with transaction() as db:
        enforce("system")
        if id==g.user["id"] or type(data.get("enabled"))!=bool:
            raise BusinessError("AUTH03")
        if not data["enabled"]:
            protect_system(db,id)
            pending = ["活动 #"+str(r[0]) for r in db.execute(
                "SELECT id FROM activities WHERE owner_id=? AND status IN ('draft','published')",(id,))]
            pending.extend("申请 #"+str(r[0]) for r in db.execute(
                "SELECT id FROM tickets WHERE assignee_id=? AND state IN ('pending','supplement')",(id,)))
            if pending:
                raise BusinessError("REV01",{"owner":"请先移交或办结" + "、".join(pending)})
        if not db.execute("""UPDATE users SET enabled=?,version=version+1,session_version=session_version+1
                          WHERE id=? AND role='admin' AND version=?""",(data["enabled"],id,data.get("version"))).rowcount:
            raise BusinessError("REV01")
        audit(db,"admin_status","user",id,data)
        return ok({"id":id})
