from datetime import datetime, timedelta


from app.auth.service import temporary_credential
from app.common.clock import now
from app.common.errors import BusinessError
from app.common.v2 import audit, granted, once, preview, verify
from app.db import transaction
from .repository import IDENTITY, pending, student


def check_permission():
    if not granted("student_manage"):
        raise BusinessError("AUTH03")


def validate(row, editing=False):
    result = {}
    for field in IDENTITY:
        if field not in row and editing:
            continue
        value = row.get(field)
        limit = {"student_no": 32, "name": 50}.get(field, 100)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or not value.strip().isprintable():
            raise BusinessError("USR01", {field: f"请输入 1～{limit} 字符的文本"})
        result[field] = value.strip()
    if not result or set(row) - set(IDENTITY):
        raise BusinessError("REQ01")
    return result


def expires():
    return (datetime.fromisoformat(now()) + timedelta(hours=24)).isoformat(" ")


def create(rows, fingerprint, batch=False):
    secrets_out = []
    credentials = [temporary_credential() for _ in rows]
    with transaction() as db:
        check_permission()

        def insert():
            ids = []
            until = expires()
            for row, (password, digest) in zip(rows, credentials, strict=True):
                no = row["student_no"]
                if db.execute("SELECT 1 FROM users WHERE account=? OR student_no=?", (no, no)).fetchone():
                    raise BusinessError("USR03", {"student_no": f"学号 {no} 已存在"})
                uid = db.execute("""
                    INSERT INTO users(account,student_no,name,college,major,class_name,role,
                                      password_hash,must_change,temp_expires_at)
                    VALUES(?,?,?,?,?,?,'student',?,1,?)
                """, (no, no, row["name"], row["college"], row["major"], row["class_name"],
                      digest, until)).lastrowid
                ids.append(uid)
                audit(db, "student_create", "user", uid)
                secrets_out.append({"id": uid, "account": no, "version": 1,
                                    "temporary_password": password, "expires_at": until})
            return {"count": len(ids)} if batch else {"id": ids[0], "version": 1}
        result = once(db, "students.create", fingerprint, insert)
    if batch:
        return {"created_count": result["count"], "credentials": secrets_out}
    return {**result, **(secrets_out[0] if secrets_out else {})}


def status_context(uid, data):
    if set(data) != {"version", "enabled"} or type(data["enabled"]) is not bool:
        raise BusinessError("REQ01")
    row = student(uid)
    if type(data["version"]) is not int or row["version"] != data["version"]:
        raise BusinessError("REV01")
    if bool(row["enabled"]) == data["enabled"]:
        raise BusinessError("REV01")
    return {"action": "status", "id": uid, **data, "pending": pending(uid)}


def status_preview(uid, data):
    ctx = status_context(uid, data)
    return {"pending": ctx["pending"], "preview_token": preview(ctx)}


def change(uid, op, data):
    secret = {}
    if op == "reset":
        password, digest = temporary_credential()
    with transaction() as db:
        check_permission()

        def apply():
            row = student(uid)
            version = data.get("version")
            if type(version) is not int or row["version"] != version:
                raise BusinessError("REV01")
            if op == "edit":
                fields = validate({k: v for k, v in data.items() if k != "version"}, editing=True)
                if "student_no" in fields:
                    if row["student_no"]:
                        raise BusinessError("USR01", {"student_no": "已登记学号不可修改"})
                    no = fields["student_no"]
                    if db.execute("SELECT 1 FROM users WHERE id<>? AND (account=? OR student_no=?)",
                                  (uid, no, no)).fetchone():
                        raise BusinessError("USR03")
                updates = ", ".join(k+"=?" for k in fields)
                db.execute(f"UPDATE users SET {updates}, version=version+1 WHERE id=?", (*fields.values(), uid))
            elif op == "status":
                ctx = status_context(uid, {k: v for k, v in data.items() if k != "preview_token"})
                verify(data.get("preview_token"), ctx)
                db.execute("UPDATE users SET enabled=?,session_version=session_version+1,version=version+1 WHERE id=?",
                           (data["enabled"], uid))
            else:
                if set(data) != {"version"}:
                    raise BusinessError("REQ01")
                until = expires()
                db.execute("""
                    UPDATE users SET password_hash=?,session_version=session_version+1,
                        must_change=1,temp_claimed=0,temp_expires_at=?,version=version+1 WHERE id=?
                """, (digest, until, uid))
                secret.update(temporary_password=password, expires_at=until)
            audit(db, "student_" + op, "user", uid, {"fields": list(fields)} if op == "edit" else None)
            return {"id": uid, "version": version + 1}
        result = once(db, f"students.{op}.{uid}", data, apply)
        return {**student(uid), **result, **secret}
