from flask import render_template, request

from app.common.clock import now
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import audit, once
from app.db import get_db, transaction
from .policy import enforce
from . import bp

KINDS = {"college":"学院", "department":"部门", "major":"专业", "grade":"年级", "class":"班级"}
COLS = {"college":"college", "department":"department", "major":"major", "grade":"entry_year", "class":"class_name"}
PARENT = {"major":"college", "grade":"major", "class":"grade"}


def listing():
    enforce("system")
    q = request.args.get("q", "").strip()
    rows = get_db().execute("""SELECT u.*, p.name parent,
        coalesce((SELECT group_concat(old_name,'、') FROM unit_aliases WHERE unit_id=u.id),'') aliases,
        trim(coalesce(c.name,'')||' '||coalesce(m.name,'')||' '||coalesce(p.name,'')) ancestors
        FROM units u LEFT JOIN units p ON p.id=u.parent_id
        LEFT JOIN units m ON m.id=p.parent_id LEFT JOIN units c ON c.id=m.parent_id
        ORDER BY u.enabled DESC,u.kind,u.name""")
    return [dict(r) for r in rows if q in r["name"] or q in r["aliases"] or q in r["ancestors"]]


@bp.get("/admin/units")
def page_units():
    return render_template("accounts/units.html", rows=listing(), kinds=KINDS)


@bp.get("/api/admin/units")
def api_units():
    return ok({"items":listing()})


def matching_users(db, row, name):
    # 学生学院和管理员所属单位分列存储，同一双身份账号可同时关联二者。
    kind = row["kind"]
    args = {"source": name}
    if kind == "college":
        return {"college": "college=:source",
                "department": "department=:source AND unit_type='college'"}, args
    if kind == "department":
        return {"department": "department=:source AND COALESCE(unit_type,'department')='department'"}, args
    column = COLS[kind]
    clauses = [column + "=:source"]
    while row["parent_id"]:
        row = db.execute("SELECT * FROM units WHERE id=?", (row["parent_id"],)).fetchone()
        parent = COLS[row["kind"]]
        clauses.append(f"{parent}=:{parent}")
        args[parent] = row["name"]
    return {column: " AND ".join(clauses)}, args


def check_dependencies(db, row):
    if db.execute("SELECT 1 FROM units WHERE parent_id=? AND enabled=1", (row["id"],)).fetchone():
        raise BusinessError("REV01", {"name":"仍有下级单位，请先迁移"})
    if row["kind"] == "college" and db.execute("""SELECT 1 FROM grants WHERE scope=? AND revoked_at IS NULL
            AND (valid_to IS NULL OR valid_to>?)""", (row["name"],now())).fetchone():
        raise BusinessError("REV01", {"name":"仍有有效授权，请先调整授权"})


def merge(db, target, source):
    if not target or not target["enabled"] or not isinstance(source,str) or not 1 <= len(source.strip()) <= 100:
        raise BusinessError("USR01")
    source = source.strip()
    if source == target["name"]:
        raise BusinessError("USR01", {"name":"请选择不同的来源单位"})
    old = db.execute("SELECT * FROM units WHERE kind=? AND parent_id IS ? AND name=?",
                     (target["kind"],target["parent_id"],source)).fetchone()
    uid = target["id"]
    if old:
        check_dependencies(db, old)
        db.execute("UPDATE units SET enabled=0,version=version+1 WHERE id=?", (old["id"],))
        db.execute("""INSERT OR IGNORE INTO unit_aliases SELECT ?,old_name,? FROM unit_aliases
                      WHERE unit_id=? AND old_name<>?""", (uid,now(),old["id"],target["name"]))
    fields, args = matching_users(db, target, source)
    assignments = ", ".join(f"{col}=CASE WHEN {match} THEN :target ELSE {col} END"
                            for col, match in fields.items())
    where = " OR ".join(fields.values())
    count = db.execute(f"UPDATE users SET {assignments},version=version+1 WHERE {where}",
                       dict(args, target=target["name"])).rowcount
    if not old and not count:
        raise BusinessError("USR01", {"name":"未找到同级单位或使用此名称的人员"})
    db.execute("INSERT OR IGNORE INTO unit_aliases VALUES(?,?,?)", (uid,source,now()))
    db.execute("UPDATE units SET version=version+1 WHERE id=?", (uid,))
    audit(db,"unit_map","unit",uid,dict(source=source,count=count))
    return {"id":uid, "count":count, "version":target["version"]+1}


@bp.post("/api/admin/units")
@bp.patch("/api/admin/units/<int:id>")
@bp.post("/api/admin/units/<int:id>/map")
def edit_unit(id=None):
    body = request.get_json()
    with transaction() as db:
        enforce("system")
        def save():
            old = db.execute("SELECT * FROM units WHERE id=?", (id,)).fetchone()
            if id and (not old or old["version"] != body.get("version")):
                raise BusinessError("REV01")
            if request.path.endswith("/map"):
                return merge(db,old,body.get("source"))
            kind = old["kind"] if old else body.get("kind")
            name = body.get("name",old["name"] if old else "")
            enabled = body.get("enabled",bool(old["enabled"]) if old else True)
            if (not isinstance(name,str) or not 1 <= len(name.strip()) <= 100 or type(enabled)!=bool
                    or not isinstance(kind,str) or kind not in KINDS):
                raise BusinessError("USR01")
            name = name.strip()
            if kind == "grade" and (not name.isascii() or not name.isdigit() or len(name)!=4
                                    or not 1900<=int(name)<=int(now()[:4])+1):
                raise BusinessError("USR01", {"name":"请填写四位入学年份"})
            parent = body.get("parent_id",old["parent_id"] if old else None)
            if old and (old["parent_id"]!=parent or body.get("kind",kind)!=kind):
                raise BusinessError("USR01", {"name":"不能直接改变类型或上级"})
            if kind in PARENT:
                if type(parent)!=int or not 0<parent<2**63 or not db.execute(
                    "SELECT 1 FROM units WHERE id=? AND enabled=1 AND kind=?",(parent,PARENT[kind])).fetchone():
                    raise BusinessError("USR01", {"name":"请选择有效上级单位"})
            elif parent is not None:
                raise BusinessError("USR01")
            if db.execute("SELECT 1 FROM units WHERE kind=? AND name=? AND parent_id IS ? AND id<>?",
                          (kind,name,parent,id or 0)).fetchone():
                raise BusinessError("REV01", {"name":"同级单位名称重复"})
            if old:
                prev = old["name"]
                if not enabled or name!=prev:
                    check_dependencies(db,old)
                    fields, args = matching_users(db, old, prev)
                    if db.execute("SELECT 1 FROM users WHERE " + " OR ".join(fields.values()), args).fetchone():
                        raise BusinessError("REV01",{"name":"仍有人员关联，请先迁移后重试"})
                if name!=prev:
                    db.execute("INSERT OR IGNORE INTO unit_aliases VALUES(?,?,?)", (id,prev,now()))
                db.execute("UPDATE units SET name=?,enabled=?,version=version+1 WHERE id=?", (name,enabled,id))
                uid = id
            else:
                uid = db.execute("INSERT INTO units(kind,name,parent_id,enabled) VALUES(?,?,?,?)",
                                 (kind,name,parent,enabled)).lastrowid
            audit(db,"unit_change","unit",uid,dict(name=name,enabled=enabled))
            return {"id":uid}
        return ok(once(db,"units",body,save))
