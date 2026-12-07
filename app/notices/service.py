from uuid import uuid4

from flask import g

from app.common.errors import BusinessError
from app.common.v2 import audit, granted, notify, once, preview, verify
from app.db import get_db, transaction
from .repository import detail

SCOPES = {"all": "全体报名", "present": "已签到", "absent": "未签到"}


def normalize(data):
    required = {"kind", "title", "body"}
    if data.get("kind") == "activity":
        required |= {"activity_id", "scope"}
        aid = data.get("activity_id")
        if (type(aid) is not int or not 0 < aid < 2**63
                or not isinstance(data.get("scope"), str) or data["scope"] not in SCOPES):
            raise BusinessError("REQ01")
    elif data.get("kind") == "campus":
        if not granted("campus_publish"):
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
    if data["kind"] == "campus":
        members = db.execute("SELECT id FROM users WHERE enabled=1 AND role='student' ORDER BY id")
        return [row[0] for row in members], "全校"
    aid = data["activity_id"]
    row = db.execute("SELECT status FROM activities WHERE id=? AND owner_id=?", (aid, g.user["id"])).fetchone()
    if not row or row["status"] == "draft":
        raise BusinessError("RES01")
    if row["status"] == "cancelled":
        raise BusinessError("ACT10")
    selected = data["scope"]
    predicate = {"all": "", "present": "AND c.id IS NOT NULL", "absent": "AND c.id IS NULL"}[selected]
    members = db.execute(f"""
        SELECT r.student_id FROM registrations r LEFT JOIN checkins c ON c.registration_id=r.id
        WHERE r.activity_id=? AND r.withdrawn_at IS NULL {predicate} ORDER BY r.student_id
    """, (aid,))
    return [row[0] for row in members], SCOPES[selected]


def prepare(data):
    data = normalize(data)
    ids, scope = audience(get_db(), data)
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
            verify(token, ["notices", data, ids])
            if not ids:
                raise BusinessError("MSG02")
            nid = notify(db, data["kind"], data["title"], data["body"], ids, "manual:" + uuid4().hex,
                         activity_id=data.get("activity_id"), sender_id=g.user["id"], scope=scope)
            audit(db, "notice_send", "notice", nid, {"scope": scope, "count": len(ids)})
            created = True
            return {"notice_id": nid}

        result = once(db, "notices." + data["kind"], data, send)
        return {**detail(result["notice_id"]), **result}, 201 if created else 200
