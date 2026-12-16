import hashlib
import secrets

from flask import g, session
from werkzeug.security import check_password_hash, generate_password_hash

from app.common.clock import now
from app.common.csrf import token
from app.common.errors import BusinessError
from app.common.v2 import audit
from app.db import get_db, transaction
from . import devices
from .repository import by_account
from .passwords import validate_password, reject


def temporary_credential():
    # 临时凭据为系统生成的 192 位随机令牌，独立于会话密钥。
    token_value = secrets.token_urlsafe(24)
    salt = secrets.token_hex(16)
    return token_value, f"temporary:{salt}:" + hashlib.sha256((salt + token_value).encode()).hexdigest()


def matches(row, password):
    if row["must_change"] and row["password_hash"].startswith("temporary:"):
        _, salt, expected = row["password_hash"].split(":")
        return secrets.compare_digest(expected, hashlib.sha256((salt + password).encode()).hexdigest())
    return check_password_hash(row["password_hash"], password)


def authenticate(account, password):
    initial = by_account(account) if 1 <= len(account) <= 254 else None
    valid = bool(initial and password and matches(initial,password))
    with transaction() as db:
        row = by_account(account) if initial else None
        if not valid or not row or row["id"]!=initial["id"] or row["password_hash"]!=initial["password_hash"]:
            result,error = "failed","AUTH02"
        elif not row["enabled"]:
            result,error = "disabled","AUTH06"
        elif row["must_change"] and (not row["temp_expires_at"] or now()>=row["temp_expires_at"]):
            result,error = "expired","AUTH06"
        elif row["must_change"] and row["temp_claimed"]:
            result,error = "claimed","AUTH07"
        else:
            result,error = "ok",None
        warning = devices.sign_in(db,account,result,row["id"] if row else None)
        if not error:
            version = row["session_version"]
            if row["must_change"]:
                db.execute("UPDATE users SET temp_claimed=1,session_version=session_version+1 WHERE id=?",
                           (row["id"],))
                version += 1
            session.clear()
            session.update(user_id=row["id"],session_version=version)
            devices.start(row["id"],version)
            token()
    if error:
        raise warning or BusinessError(error)
    return row


def change_password(data):
    required = {"new_password", "confirm_password"}
    if not g.user["must_change"]:
        required.add("current_password")
    if set(data) != required or not all(isinstance(value, str) for value in data.values()):
        raise BusinessError("REQ01")
    new = data["new_password"]
    row = get_db().execute("SELECT * FROM users WHERE id=?", (g.user["id"],)).fetchone()
    if not g.user["must_change"] and not matches(row, data["current_password"]):
        reject("当前密码错误", "current_password")
    validate_password(new, data["confirm_password"], row)
    if matches(row, new):
        reject("新密码不能与当前密码相同")
    digest = generate_password_hash(new)
    with transaction() as db:
        result = db.execute("""
            UPDATE users SET password_hash=?, session_version=session_version+1,
                version=version+1, must_change=0, temp_claimed=0, temp_expires_at=NULL
            WHERE id=? AND enabled=1 AND session_version=?
                AND (must_change=0 OR (temp_claimed=1 AND temp_expires_at>?))
        """, (digest, row["id"], session["session_version"], now()))
        if not result.rowcount:
            raise BusinessError("AUTH01")
        db.execute("UPDATE challenges SET status='expired' WHERE user_id=?", (row["id"],))
        audit(db, "password_change", "user", row["id"])
    session.clear()
