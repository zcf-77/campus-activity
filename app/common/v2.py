import hashlib
import hmac
import json
import re
from datetime import datetime
from io import BytesIO
from uuid import uuid4

from flask import current_app, g, request
from itsdangerous import BadData, URLSafeSerializer
from PIL import Image, ImageOps

from ..db import get_db
from . import clock
from .errors import BusinessError

CATEGORIES = ("志愿服务", "学术讲座", "文体活动", "社会实践", "创新创业", "其他活动")


def phase(a, now=None):
    if a["status"] != "published":
        return a["status"]
    now = now or clock.now()
    for field, state in (("reg_start", "waiting"), ("reg_end", "open"),
                         ("start_at", "closed"), ("end_at", "running")):
        if now < a[field]:
            return state
    return "pending"


def granted(permission):
    from app.accounts.policy import can
    return can(permission)


def audit(db, action, target_type, target_id, summary=None):
    db.execute("""INSERT INTO audit_logs(actor_id,action,target_type,target_id,outcome,summary,created_at)
                  VALUES(?,?,?,?,'success',?,?)""",
               (g.user["id"] if g.get("user") else None, action, target_type, str(target_id),
                json.dumps(summary or {}, ensure_ascii=False), clock.now()))


def notify(db, kind, title, body, ids, event_key, activity_id=None, sender_id=None, scope="本人"):
    row = db.execute("SELECT id FROM notifications WHERE event_key=?", (event_key,)).fetchone()
    if row:
        return row[0]
    channel = {"credit":"credit","full":"full","pending":"settle","checkin-open":"start",
               "student-checkin":"checkin","student-deadline":"deadline","student-start":"start"}.get(event_key.split(":")[0])
    if event_key.startswith("ticket:alert:"):
        channel = "review"
    if channel:
        muted = {r[0] for r in db.execute("SELECT user_id FROM preferences WHERE channel=? AND enabled=0",(channel,))}
        ids = [uid for uid in ids if uid not in muted]
    nid = db.execute("""INSERT INTO notifications(kind,title,body,event_key,activity_id,sender_id,scope,sent_at)
                        VALUES(?,?,?,?,?,?,?,?)""",
                     (kind, title, body, event_key, activity_id, sender_id, scope, clock.now())).lastrowid
    db.executemany("INSERT INTO recipients(notice_id,user_id) VALUES(?,?)",
                   [(nid, uid) for uid in set(ids)])
    return nid


def digest(data):
    raw = json.dumps(data, sort_keys=True, default=str).encode()
    return hmac.new(current_app.secret_key.encode(), raw, hashlib.sha256).hexdigest()


def signer():
    return URLSafeSerializer(current_app.secret_key, salt="campus-preview")


def preview(data):
    return signer().dumps([g.user["id"], clock.now(), digest(data)])


def verify(token, data):
    try:
        uid, stamp, fingerprint = signer().loads(token or "")
        age = datetime.fromisoformat(clock.now()) - datetime.fromisoformat(stamp)
        if uid == g.user["id"] and 0 <= age.total_seconds() < 600 and fingerprint == digest(data):
            return True
    except (BadData, TypeError, ValueError, AttributeError):
        pass
    raise BusinessError("REV02")


def payload():
    if request.is_json:
        return request.get_json().copy()
    return {k: v for k, v in request.form.items() if k not in ("request_key", "csrf_token")}


def once(db, operation, data, fn):
    key = request.headers.get("Idempotency-Key") or request.form.get("request_key", "")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", key):
        raise BusinessError("REQ01")
    args = (g.user["id"], key)
    fingerprint = digest([request.method, request.path, operation, data])
    row = db.execute("SELECT * FROM request_receipts WHERE user_id=? AND request_key=?", args).fetchone()
    if row:
        if row["fingerprint"] != fingerprint:
            raise BusinessError("REQ05")
        return json.loads(row["result"])
    if not db.in_transaction:
        raise RuntimeError("业务写入与回执必须同事务")
    result = fn()
    safe = {k: v for k, v in result.items() if k.endswith("_id") or k in (
        "id", "version", "count", "created", "status", "registered", "settled", "total", "state", "method", "checked_at", "remaining", "position", "held_until")}
    db.execute("INSERT INTO request_receipts VALUES(?,?,?,?,?,?)",
               (*args, operation, fingerprint, json.dumps(safe), clock.now()))
    return result


def receipt(key):
    row = get_db().execute("SELECT operation,result FROM request_receipts WHERE user_id=? AND request_key=?",
                           (g.user["id"], key)).fetchone()
    if not row:
        raise BusinessError("RES01")
    if row["operation"].startswith("students.") and not granted("student_manage"):
        raise BusinessError("AUTH03")
    if row["operation"] == "notices.campus" and not granted("campus_publish"):
        raise BusinessError("AUTH03")
    return dict(operation=row["operation"], **json.loads(row["result"]))


def save_image(file, avatar=False):
    raw = file.read(5000001)
    if len(raw) > 5000000:
        raise BusinessError("FILE01")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as img:
            if img.width * img.height > 20000000:
                raise BusinessError("FILE02")
            image = ImageOps.exif_transpose(img).convert("RGB")
            image = ImageOps.fit(image, (320, 320) if avatar else (1280, 720), Image.Resampling.LANCZOS)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise BusinessError("FILE02") from exc
    root = current_app.config["MEDIA_ROOT"]
    root.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex + ".jpg"
    image.save(root / key, quality=88)
    return key
