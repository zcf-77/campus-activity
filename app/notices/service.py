from uuid import uuid4

from flask import g

from app.common.errors import BusinessError
from app.common.v2 import audit, granted, notify, once, preview, verify
from app.db import get_db, transaction
from .repository import detail

SCOPES = {"all": "全体报名", "present": "已签到", "absent": "未签到"}


ORG = ("college", "major", "entry_year", "class_name")
SCOPES.update(promo="活动宣传", selected="指定学生")


def normalize(data):
    from app.accounts.policy import can
    required = {"kind", "title", "body"} | (data.keys() & {"pinned","parent_id","planned_at","draft_id"})
    if type(data.get("pinned",False)) is not bool:
        raise BusinessError("REQ01")
    if "planned_at" in data:
        from datetime import datetime
        try:
            stamp = datetime.fromisoformat(data["planned_at"])
            if stamp.tzinfo is not None:
                raise ValueError
            data["planned_at"]=stamp.isoformat(" ", timespec="seconds")
        except (TypeError, ValueError):
            raise BusinessError("ACT04") from None
    if data.get("kind") == "activity":
        required |= {"activity_id", "scope"}
        aid = data.get("activity_id")
        if (type(aid) is not int or not 0 < aid < 2**63
                or not isinstance(data.get("scope"), str) or data["scope"] not in SCOPES):
            raise BusinessError("REQ01")
        if data["scope"] == "selected":
            required.add("students")
            if not isinstance(data.get("students"), list) or not all(
                    isinstance(x, str) and x.strip() for x in data["students"]):
                raise BusinessError("REQ01")
    elif data.get("kind") in ("campus", "college"):
        org = data.get("filters", {})
        if not isinstance(org, dict) or org.keys() - set(ORG) or any(
                not isinstance(v, str) or len(v)>100 for v in org.values()):
            raise BusinessError("REQ01")
        if "filters" in data:
            required.add("filters")
        if data["kind"] == "college":
            if not org.get("college"):
                raise BusinessError("REQ01")
            if not (can("college", org["college"]) or granted("campus_publish")):
                raise BusinessError("AUTH03")
        elif not granted("campus_publish"):
            raise BusinessError("AUTH03")
    else:
        raise BusinessError("MSG01")
    for field, limit in [("title", 100), ("body", 2000)]:
        text = data.get(field)
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= limit:
            raise BusinessError("MSG01", {field: f"请输入 1～{limit} 字"})
        data[field] = text.strip()
    if set(data) != required:
        raise BusinessError("REQ01")
    return data


def audience(db, data):
    from app.activities.scope import eligible
    from app.activities.team import allowed
    from app.common.clock import now
    if data["kind"] in ("campus","college"):
        org = data.get("filters", {})
        members = db.execute("SELECT * FROM users WHERE enabled=1 AND (role='student' OR dual=1) ORDER BY id")
        ids = [r["id"] for r in members if all(not org.get(k) or str(r[k] or "") == org[k] for k in ORG)]
        return ids, " / ".join(org[k] for k in ORG if org.get(k)) or "全校"
    aid = data["activity_id"]
    row = db.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not row or row["status"] == "draft" or (row["owner_id"] != g.user["id"] and not allowed(db, aid, g.user["id"], "notice")):
        raise BusinessError("RES01")
    if row["status"] == "cancelled":
        raise BusinessError("ACT10")
    selected = data["scope"]
    if selected == "promo":
        if row["reg_end"] <= now():
            raise BusinessError("REG02")
        users = db.execute("""SELECT id FROM users WHERE enabled=1 AND (role='student' OR dual=1)
            AND NOT EXISTS (SELECT 1 FROM preferences WHERE user_id=users.id AND channel='events' AND enabled=0)
            AND NOT EXISTS (SELECT 1 FROM registrations WHERE activity_id=? AND student_id=users.id
                            AND withdrawn_at IS NULL) ORDER BY id""", (aid,))
        return [r[0] for r in users if eligible(db, aid, r[0])], SCOPES[selected]
    members = db.execute("""SELECT r.student_id,coalesce(u.student_no,u.account) student_no,c.id checked
        FROM registrations r JOIN users u ON u.id=r.student_id LEFT JOIN checkins c ON c.registration_id=r.id
        WHERE r.activity_id=? AND r.withdrawn_at IS NULL AND u.enabled=1 ORDER BY r.student_id""", (aid,))
    ids = [r[0] for r in members if selected == "all" or selected == "present" and r["checked"]
           or selected == "absent" and not r["checked"]
           or selected == "selected" and r["student_no"] in data["students"]]
    return ids, SCOPES[selected]


def recipients(data):
    db = get_db()
    ids, scope = audience(db, normalize(dict(data, title="名单", body="名单")))
    from .plans import check_parent
    ids = check_parent(db,data,ids)
    active = set(ids)
    labels = [r[1][:1] + "同学 · " + r[2][-4:] for r in db.execute(
        "SELECT id,name,coalesce(student_no,account) FROM users ORDER BY id") if r[0] in active]
    return dict(count=len(ids), scope=scope, labels=labels)


def prepare(data):
    data = normalize(data)
    ids, scope = audience(get_db(), data)
    from .plans import check_parent
    ids = check_parent(get_db(),data,ids)
    if not ids:
        raise BusinessError("MSG02")
    return {"count": len(ids), "scope": scope, "preview_token": preview(["notices", data, ids])}


def publish(data):
    token = data.pop("preview_token", None)
    with transaction() as db:
        data = normalize(data)
        created = False

        def send():
            nonlocal created
            ids, scope = audience(db, data)
            from .plans import check_parent
            ids = check_parent(db,data,ids)
            verify(token, ["notices", data, ids])
            if not ids:
                raise BusinessError("MSG02")
            import json
            from . import plans
            from app.common.clock import now
            pid = data.get("draft_id")
            if pid:
                if type(pid) is not int or not 0<pid<2**63:
                    raise BusinessError("REQ01")
                if not db.execute("""UPDATE dispatch_plans SET state='discarded'
                    WHERE id=? AND owner_id=? AND state IN ('draft','review')""",(pid,g.user["id"])).rowcount:
                    raise BusinessError("REV01")
            if data.get("planned_at"):
                if data["planned_at"] <= now():
                    raise BusinessError("ACT04")
                plan=db.execute("""INSERT INTO dispatch_plans(owner_id,payload,snapshot,planned_at,state)
                    VALUES(?,?,?,?,'scheduled')""",(g.user["id"],json.dumps(data),json.dumps(ids),
                                                    data["planned_at"])).lastrowid
                return {"plan_id":plan, "status":"scheduled"}
            nid=plans.deliver(db,data,ids,scope,"manual:"+uuid4().hex)
            created = True
            return {"notice_id": nid}

        result = once(db, "notices." + data["kind"], data, send)
        if "plan_id" in result:
            return result, 200
        return {**detail(result["notice_id"]), **result}, 201 if created else 200
