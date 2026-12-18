"""已报名学生的补签与本人积分争议。"""
from datetime import datetime, timedelta
from io import BytesIO
from uuid import uuid4

from flask import current_app, g, request
from PIL import Image, ImageOps

from app.accounts.reviews import may_handle, review_handlers
from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db, transaction
from . import bp


def deadline(stamp, days=1):
    return (datetime.fromisoformat(stamp) + timedelta(days=days)).isoformat(" ")


def outstanding(db, rid, kind):
    return db.execute("""SELECT * FROM tickets WHERE registration_id=? AND kind=?
                         AND state IN ('pending','supplement')""", (rid, kind)).fetchone()


@bp.app_template_global()
def participation_action(a):
    if not a.get("active"):
        return None
    if a["status"] == "published" and not a["checked_at"]:
        kind, limit = "makeup", deadline(a["end_at"])
        if clock.now() < a["checkin_end"]:
            return None
    elif a["status"] == "settled" and not a["credited_at"]:
        kind, limit = "appeal", deadline(a["settled_at"], 7)
    else:
        return None
    opened = outstanding(get_db(), a["registration_id"], kind)
    if opened or clock.now() < limit:
        return dict(kind=kind, deadline=limit, submitted=bool(opened))


def evidence(raw):
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as source:
            if source.width * source.height > 20_000_000:
                raise BusinessError("FILE02")
            picture = ImageOps.exif_transpose(source).convert("RGB")
            picture.thumbnail((2048, 2048))
    except (Image.DecompressionBombError, OSError, ValueError) as error:
        raise BusinessError("FILE02") from error
    root = current_app.config["MEDIA_ROOT"]
    root.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex + ".jpg"
    picture.save(root / key, quality=90)
    return key


def positive(value):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 19:
        value = int(value)
    if type(value) is not int or not 0 < value < 2**63:
        raise BusinessError("REQ01")
    return value


def validate(db, row, kind, record, now):
    if kind == "makeup":
        if (record or row["status"] != "published" or row["checked_at"]
                or not row["checkin_end"] <= now < deadline(row["end_at"])):
            raise BusinessError("CHK06")
        return
    if kind != "appeal" or row["status"] != "settled":
        raise BusinessError("REQ01")
    records = db.execute("""SELECT id,credited_at FROM credit_ledger
                            WHERE student_id=? AND activity_id=?""", (g.user["id"], row["id"])).fetchall()
    valid = {r["id"]:r["credited_at"] for r in records}
    if (record is not None and record not in valid) or (record is None and records):
        raise BusinessError("RES01")
    start = valid.get(record, row["settled_at"])
    if not start <= now < deadline(start, 7):
        raise BusinessError("TKT01")


@bp.post("/api/me/participation-tickets")
@require("student")
def submit_request():
    body = v2.payload()
    if (request.args or request.files.keys() - {"evidence"}
            or body.keys() - {"kind", "registration_id", "record_id", "reason"}):
        raise BusinessError("REQ01")
    rid = positive(body.get("registration_id"))
    kind = body.get("kind")
    record = positive(body["record_id"]) if body.get("record_id") else None
    reason = body.get("reason")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise BusinessError("CHK07" if kind == "makeup" else "REQ01", {"reason": "请填写 1 至 500 字的申请理由"})
    uid = g.user["id"]
    file = request.files.get("evidence")
    raw = file.read(5_000_001) if file else None
    if raw and len(raw) > 5_000_000:
        raise BusinessError("FILE01")
    if file and not raw:
        raise BusinessError("FILE02")
    image_key = None
    try:
        with transaction() as db:
            def create():
                nonlocal image_key
                now = clock.now()
                row = db.execute("""SELECT a.*, c.checked_at FROM registrations r
                    JOIN activities a ON a.id=r.activity_id LEFT JOIN checkins c ON c.registration_id=r.id
                    WHERE r.id=? AND r.student_id=? AND r.withdrawn_at IS NULL""", (rid, uid)).fetchone()
                if not row:
                    raise BusinessError("RES01")
                validate(db, row, kind, record, now)
                if outstanding(db, rid, kind):
                    raise BusinessError("TKT01")
                if raw:
                    image_key = evidence(raw)
                number = db.execute("""INSERT INTO tickets(kind,applicant_id,activity_id,registration_id,
                    record_id,reason,media_key,submitted_at) VALUES(?,?,?,?,?,?,?,?)""",
                    (kind, uid, row["id"], rid, record, reason.strip(), image_key, now)).lastrowid
                db.execute("""INSERT INTO ticket_events(ticket_id,actor_id,action,to_state,created_at)
                              VALUES(?,?,'submit','pending',?)""", (number, uid, now))
                label = "补签" if kind == "makeup" else "积分申诉"
                v2.notify(db, "system", f"新{label}申请", f"《{row['title']}》新增申请 #{number}，请前往审核中心处理。",
                          [row["owner_id"]], f"ticket:new:{number}", row["id"])
                v2.audit(db, "ticket_submit", "ticket", number)
                return {"ticket_id": number}
            result = v2.once(db, "participation.ticket", dict(body, image=v2.digest(raw) if raw else None), create)
    except Exception:
        if image_key and not get_db().execute("SELECT id FROM tickets WHERE media_key=?", (image_key,)).fetchone():
            (current_app.config["MEDIA_ROOT"] / image_key).unlink(missing_ok=True)
        raise
    return ok(result)


def close_manual(db, rid, number, uid, reason, stamp):
    from app.accounts.reviews import expire_makeups, reassign_invalid
    expire_makeups(db)
    reassign_invalid(db)
    pending = outstanding(db, rid, "makeup")
    if pending:
        if pending["assignee_id"] not in (None,uid):
            raise BusinessError("TKT01")
        tid = pending["id"]
        db.execute("UPDATE checkins SET ticket_id=? WHERE id=?", (tid, number))
        db.execute("""UPDATE tickets SET state='approved',comment=?,assignee_id=?,closed_at=?,
                      version=version+1 WHERE id=?""", (reason, uid, stamp, tid))
        db.execute("""INSERT INTO ticket_events(ticket_id,actor_id,action,from_state,to_state,comment,created_at)
                      VALUES(?,?,'approve',?,'approved',?,?)""", (tid, uid, pending["state"], reason, stamp))


def approve_makeup(db, ticket, data):
    now = clock.now()
    uid = g.user["id"]
    row = db.execute("""SELECT a.owner_id FROM activities a JOIN registrations r ON r.activity_id=a.id
                       LEFT JOIN checkins c ON c.registration_id=r.id
                       WHERE a.id=? AND a.status='published' AND a.start_at<=? AND r.id=?
                       AND r.student_id=? AND r.withdrawn_at IS NULL AND c.id IS NULL""",
                     (ticket["activity_id"], now, ticket["registration_id"], ticket["applicant_id"])).fetchone()
    if not row or not may_handle(ticket):
        raise BusinessError("CHK06")
    note = (data.get("comment") or "").strip() or "已核实补签申请"
    if len(note) > 500:
        raise BusinessError("CHK07")
    db.execute("""INSERT INTO checkins(registration_id,checked_at,method,operator_id,reason,ticket_id)
                  VALUES(?,?,'manual',?,?,?)""", (ticket["registration_id"], now, uid, note, ticket["id"]))
    v2.audit(db, "manual", "activity", ticket["activity_id"], {"ticket_id": ticket["id"]})


review_handlers["makeup"] = approve_makeup
