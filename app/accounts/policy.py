from flask import g
from app.common.clock import now
from app.common.errors import BusinessError
from app.db import get_db


def active(uid):
    stamp = now()
    return list(get_db().execute("""
        SELECT capability,scope FROM grants WHERE user_id=? AND revoked_at IS NULL
         AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)
        UNION SELECT permission,'' FROM admin_grants WHERE admin_id=?
    """, (uid, stamp, stamp, uid)))


def scopes():
    return {r[1] for r in active(g.user["id"]) if r[0] == "college" and r[1]} if g.user and g.user["role"] == "admin" else set()


def can(capability, scope=None):
    if not g.user or g.user["role"] != "admin":
        return False
    return any(r[0] == capability and (scope is None or not r[1] or r[1] == scope)
               for r in active(g.user["id"]))


def enforce(capability):
    if not can(capability):
        raise BusinessError("AUTH03")
