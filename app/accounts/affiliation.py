"""目录按所属单位逐级匹配。允许保留尚未纳入目录的历史自填项。"""
from app.common.errors import BusinessError

LEVELS = (("college", "college", "学院"), ("major", "major", "专业"),
          ("grade", "entry_year", "入学年份"), ("class", "class_name", "班级"))


def check_student(db, values):
    parent = None
    for kind, field, label in LEVELS:
        name = values.get(field)
        if name in ("", None):
            return
        row = db.execute("""SELECT id,enabled FROM units WHERE kind=? AND parent_id IS ?
                          AND name=?""", (kind,parent,str(name))).fetchone()
        if row:
            if not row["enabled"]:
                raise BusinessError("USR01", {field:f"该{label}已停用，请重新选择"})
            parent = row["id"]
            continue
        if parent is not None and db.execute(
                "SELECT 1 FROM units WHERE kind=? AND name=? AND enabled=1", (kind,str(name))).fetchone():
            raise BusinessError("USR01", {field:f"该{label}不属于当前选择，请核对上级单位"})
        # 尚未编入目录的自填上级没有可用于校验的目录编号。
        return


def unit_type(db, name, kind=None):
    matches = {r["kind"]:r["enabled"] for r in db.execute(
        "SELECT kind,enabled FROM units WHERE name=? AND kind IN ('college','department')",(name,))}
    if kind is None:
        kind = "college" if matches.get("college") else "department"
    if kind not in ("college","department"):
        raise BusinessError("USR01", {"unit_type":"请选择单位类型"})
    if matches and not matches.get(kind):
        raise BusinessError("USR01", {"department":"请选择当前类型下已启用的单位"})
    return kind
