from datetime import datetime, timedelta
from hashlib import sha256
import secrets

from flask import g, request, session
from app.common.clock import now
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import transaction,get_db
from . import bp


def after(seconds):
    return (datetime.fromisoformat(now())+timedelta(seconds=seconds)).isoformat(" ")


def key(value):
    return sha256(value.encode()).hexdigest()


def sign_in(account, valid, uid):
    source = key(request.remote_addr+"|"+account.strip().casefold())
    device = request.user_agent.string[:150]
    with transaction() as db:
        count = db.execute("""SELECT count(*) FROM login_events WHERE source_key=? AND result='failed'
              AND occurred_at>? AND id>COALESCE((SELECT max(id) FROM login_events
               WHERE source_key=? AND result='ok'),0)""",(source,after(-900),source)).fetchone()[0]
        if count>=5:
            raise BusinessError("AUTH08")
        db.execute("INSERT INTO login_events(user_id,source_key,device,result,occurred_at) VALUES(?,?,?,?,?)",
                   (uid,source,device,"ok" if valid else "failed",now()))


def start(uid,version):
    token=secrets.token_urlsafe(32)
    session["device"]=token
    session["device_id"]=get_db().execute("""INSERT INTO sessions
        (user_id,token_hash,device,issued_at,last_seen,expires_at,session_version)
        VALUES(?,?,?,?,?,?,?)""",(uid,key(token),request.user_agent.string[:150],
                                   now(),now(),after(86400),version)).lastrowid


def valid(uid):
    if "device" not in session:
        return False
    return bool(get_db().execute("""SELECT 1 FROM sessions WHERE user_id=? AND token_hash=?
        AND revoked_at IS NULL AND expires_at>? AND session_version=?""",
        (uid,key(session["device"]),now(),session.get("session_version"))).fetchone())


@bp.get("/api/me/sessions")
def devices():
    rows=get_db().execute("""SELECT id,device,issued_at FROM sessions WHERE user_id=?
        AND revoked_at IS NULL AND expires_at>? AND session_version=? ORDER BY id DESC""",
        (g.user["id"],now(),session["session_version"]))
    return ok({"devices":[dict(r,current=r["id"]==session.get("device_id")) for r in rows]})


@bp.get("/api/me/logins")
def history():
    rows=get_db().execute("SELECT device,result,occurred_at FROM login_events WHERE user_id=? ORDER BY id DESC LIMIT 10",
                          (g.user["id"],))
    return ok({"events":[dict(r) for r in rows]})


@bp.delete("/api/me/sessions/<int:id>")
@bp.post("/api/me/sessions/revoke-others")
def revoke(id=None):
    with transaction() as db:
        result=db.execute("""UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL
            AND id<>? AND (? IS NULL OR id=?)""",(now(),g.user["id"],session.get("device_id",0),id,id))
        if id and not result.rowcount:
            raise BusinessError("RES01")
    return ok({"count":result.rowcount})
