from flask import render_template, request
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import audit, once
from app.db import get_db, transaction
from .policy import enforce
from . import bp

KINDS={"college":"学院","department":"部门","major":"专业","class":"班级"}
COLS={"college":"college","department":"department","major":"major","class":"class_name"}


def listing():
    enforce("system")
    return [dict(r) for r in get_db().execute("""SELECT u.*,p.name parent FROM units u
        LEFT JOIN units p ON p.id=u.parent_id ORDER BY u.kind,u.name""")]


@bp.get("/admin/units")
def page_units():
    return render_template("accounts/units.html",rows=listing(),kinds=KINDS)


@bp.get("/api/admin/units")
def api_units():
    return ok({"items":listing()})


@bp.post("/api/admin/units")
@bp.patch("/api/admin/units/<int:id>")
@bp.post("/api/admin/units/<int:id>/map")
def edit_unit(id=None):
    body=request.get_json()
    with transaction() as db:
        enforce("system")
        def save():
            old=db.execute("SELECT * FROM units WHERE id=?",(id,)).fetchone()
            if id and (not old or old["version"]!=body.get("version")):
                raise BusinessError("REV01")
            if request.path.endswith("/map"):
                source=body.get("source")
                if not old["enabled"] or not isinstance(source,str) or not source.strip() or db.execute(
                    "SELECT 1 FROM units WHERE kind=? AND enabled=1 AND name=?",(old["kind"],source)).fetchone():
                    raise BusinessError("USR01")
                col=COLS[old["kind"]]
                sql=f"UPDATE users SET {col}=?,version=version+1 WHERE {col}=?"
                args=[old["name"],source.strip()]
                if old["parent_id"]:
                    parent=db.execute("SELECT * FROM units WHERE id=?",(old["parent_id"],)).fetchone()
                    sql+=f" AND {COLS[parent['kind']]}=?"
                    args.append(parent["name"])
                count=db.execute(sql,args).rowcount
                audit(db,"unit_map","unit",id,dict(source=source,count=count))
                return {"id":id,"count":count}
            kind=old["kind"] if old else body.get("kind")
            name=body.get("name")
            enabled=body.get("enabled",True)
            if (not isinstance(name,str) or not 1<=len(name.strip())<=100 or type(enabled)!=bool
                    or not isinstance(kind,str) or kind not in KINDS):
                raise BusinessError("USR01")
            name=name.strip()
            parent=old["parent_id"] if old else body.get("parent_id")
            if kind in ("major","class"):
                expected="college" if kind=="major" else "major"
                if not db.execute("SELECT 1 FROM units WHERE id=? AND enabled=1 AND kind=?",
                                  (str(parent),expected)).fetchone():
                    raise BusinessError("USR01")
            else:
                parent=None
            if db.execute("SELECT 1 FROM units WHERE kind=? AND name=? AND parent_id IS ? AND id<>?",
                          (kind,name,parent,id or 0)).fetchone():
                raise BusinessError("REV01")
            if old:
                prev=old["name"]
                col=COLS[kind]
                if not enabled or name!=prev:
                    if (db.execute("SELECT 1 FROM units WHERE parent_id=? AND enabled=1",(id,)).fetchone() or
                        db.execute(f"SELECT 1 FROM users WHERE {col}=?",(prev,)).fetchone() or
                        db.execute("SELECT 1 FROM grants WHERE scope=? AND revoked_at IS NULL",(prev,)).fetchone()):
                        raise BusinessError("REV01",{"name":"仍有下级单位、人员或授权，请先迁移后重试"})
                db.execute("UPDATE units SET name=?,enabled=?,version=version+1 WHERE id=?",(name,enabled,id))
                uid=id
            else:
                uid=db.execute("INSERT INTO units(kind,name,parent_id) VALUES(?,?,?)",(kind,name,parent)).lastrowid
            audit(db,"unit_change","unit",uid,dict(name=name,enabled=enabled))
            return {"id":uid}
        return ok(once(db,"units",body,save))
