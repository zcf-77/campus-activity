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


def limited(code, stamp):
    retry = (stamp + timedelta(minutes=15)).isoformat(" ")
    seconds = int((stamp + timedelta(minutes=15) - datetime.fromisoformat(now())).total_seconds())
    error = BusinessError(code, {"retry_at": retry, "retry_in": max(0, seconds)})
    error.message = f"登录失败次数过多，请于 {retry} 重试"
    return error


def sign_in(db, account, result, uid):
    identity = f"user:{uid}" if uid else "name:"+account.strip().casefold()
    source = key(f"{request.remote_addr}|{identity}")
    stamp = datetime.fromisoformat(now())
    window = timedelta(minutes=15)
    failures = [datetime.fromisoformat(r[0]) for r in db.execute("""
        SELECT occurred_at FROM login_events WHERE source_key=? AND result='failed'
        AND id>COALESCE((SELECT max(id) FROM login_events WHERE source_key=? AND result='ok'),0)
        ORDER BY id DESC LIMIT 5""", (source,source))]
    if len(failures)==5 and failures[0]-failures[-1]<window and stamp<failures[0]+window:
        raise limited("AUTH08",failures[0])
    db.execute("INSERT INTO login_events(user_id,source_key,device,result,occurred_at) VALUES(?,?,?,?,?)",
               (uid,source,request.user_agent.string[:150],result,stamp.isoformat(" ")))
    if result=="failed" and len(failures)>=4 and stamp-failures[3]<window:
        return limited("AUTH02",stamp)
    return None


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
