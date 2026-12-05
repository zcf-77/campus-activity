import re

from flask import g

from app.common.errors import BusinessError
from app.common.v2 import audit, once
from app.db import transaction
from .repository import personal_data


def update(data, image=False):
    changes = dict(data)
    version = changes.pop("version", None)
    allowed = {"avatar_key"} if image else {"mobile", "email", "hide_time_help"}
    if type(version) is not int or not changes or set(changes) - allowed:
        raise BusinessError("REQ01")
    if "hide_time_help" in changes:
        if g.user["role"] != "admin":
            raise BusinessError("AUTH03")
        if type(changes["hide_time_help"]) is not bool:
            raise BusinessError("USR01")
    for key, pattern in (("mobile", r"1[3-9][0-9]{9}"), ("email", r"[^@\s]+@[^@\s]+\.[^@\s]+")):
        if key not in changes:
            continue
        value = changes[key] if changes[key] is not None else ""
        if not isinstance(value, str) or len(value) > 254 or (value.strip() and not re.fullmatch(pattern, value.strip())):
            raise BusinessError("USR01", {key: "请检查手机号码" if key == "mobile" else "请检查邮箱格式"})
        changes[key] = value.strip() or None
    with transaction() as db:
        def save():
            uid = g.user["id"]
            fields = ", ".join(key + "=?" for key in changes)
            result = db.execute(f"UPDATE users SET {fields},version=version+1 WHERE id=? AND version=?",
                                (*changes.values(), uid, version))
            if not result.rowcount:
                raise BusinessError("REV01")
            audit(db, "avatar_update" if image else "profile_update", "user", uid, {"fields": list(changes)})
            return {"id": uid, "version": version + 1}
        once(db, "profile", data, save)
        row = personal_data(g.user["id"])
        return {**{k: row[k] for k in ("mobile", "email", "hide_time_help", "version")},
                "avatar_url": "/api/me/avatar" if row["avatar_key"] else None}
