import secrets
from app.auth.passwords import validate_password, reject, close_recovery
from flask import session,request,current_app,render_template
from werkzeug.security import generate_password_hash
from app.auth.repository import by_account
from app.auth.service import matches
from app.auth.devices import key,after
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.clock import now
from app.common.v2 import audit,digest,notify
from app.db import get_db,transaction
from . import bp

_mail={}


def enabled():
    row = get_db().execute("SELECT demo FROM system_settings WHERE id=1").fetchone()
    return current_app.config.get("DEMO_INBOX",False) and (row is None or bool(row[0]))


def ref():
    return session.setdefault("mail_ref",secrets.token_urlsafe(24))


def issue(db,uid,channel,box):
    stamp=now()
    row=db.execute("SELECT sent_at FROM challenges WHERE user_id=? ORDER BY id DESC LIMIT 1",(uid,)).fetchone()
    if row and row[0]>after(-60) and channel!="manual":
        raise BusinessError("AUTH09")
    db.execute("UPDATE challenges SET status='expired' WHERE user_id=?",(uid,))
    code=f"{secrets.randbelow(1000000):06d}"
    cid=db.execute("""INSERT INTO challenges(user_id,session_ref,purpose,channel,code_hash,sent_at,expires_at,status)
        VALUES(?,?,'reset',?,?,?,?,'issued')""",(uid,box,channel,digest([box,code]),stamp,after(300))).lastrowid
    for k,v in list(_mail.items()):
        if v[2]<=stamp:
            _mail.pop(k,None)
    _mail[box]=(cid,code,after(300))
    return cid


@bp.get("/recover")
def public_recover():
    return render_template("auth/recover.html",mail=enabled())


@bp.post("/api/recovery/challenges")
def public_issue():
    data=request.get_json()
    channel=data.get("channel")
    if not enabled() or channel not in ("email","mobile"):
        raise BusinessError("AUTH03")
    row=by_account(str(data.get("identifier","")).strip())
    if not row or not row[channel] or not row["enabled"]:
        raise BusinessError("AUTH06")
    with transaction() as db:
        cid=issue(db,row["id"],channel,ref())
    return ok(dict(challenge_id=cid,resend=60,expires_in=300,channel="***"+row[channel][-3:]))


@bp.get("/api/demo/inbox")
def public_mail():
    box=ref()
    item=_mail.get(box)
    if not enabled() or not item or item[2]<=now() or not get_db().execute(
        "SELECT 1 FROM challenges WHERE session_ref=? AND id=? AND status='issued'",(box,item[0])).fetchone():
        raise BusinessError("AUTH09")
    return ok(dict(challenge_id=item[0],code=item[1]))


@bp.post("/api/recovery/verify")
def public_verify():
    data=request.get_json()
    if set(data)!={"challenge_id","code"}:
        raise BusinessError("REQ01")
    box=ref()
    with transaction() as db:
        row=db.execute("""SELECT * FROM challenges WHERE session_ref=? AND id=? AND status='issued'
                        AND expires_at>? AND attempts<5""",(box,str(data.get("challenge_id")),now())).fetchone()
        if not row:
            raise BusinessError("AUTH09")
        if secrets.compare_digest(row["code_hash"],digest([box,data.get("code")])):
            secret=secrets.token_urlsafe(32)
            db.execute("UPDATE challenges SET status='verified',code_hash=?,expires_at=? WHERE id=?",
                       (key(secret),after(300),row["id"]))
            _mail.pop(box,None)
            return ok(dict(token=secret))
        db.execute("""UPDATE challenges SET attempts=attempts+1,
            status=CASE WHEN attempts>=4 THEN 'expired' ELSE status END WHERE id=?""",(row["id"],))
    raise BusinessError("AUTH09",{"code":f"验证码错误，还可尝试 {4-row['attempts']} 次"})


@bp.post("/api/recovery/reset")
def public_reset():
    data=request.get_json()
    if set(data)!={"token","new_password","confirm_password"}:
        raise BusinessError("REQ01")
    new=data.get("new_password")
    with transaction() as db:
        row=db.execute("""SELECT * FROM challenges WHERE session_ref=? AND code_hash=? AND status='verified'
                        AND expires_at>?""",(ref(),key(str(data.get("token"))),now())).fetchone()
        if not row:
            raise BusinessError("AUTH09")
        uid=row["user_id"]
        user=db.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
        if not user["enabled"]:
            raise BusinessError("AUTH06")
        validate_password(new,data.get("confirm_password"),user)
        if matches(user,new):
            reject("新密码不能与原密码相同")
        db.execute("""UPDATE users SET password_hash=?,session_version=session_version+1,version=version+1,
                   must_change=0,temp_claimed=0,temp_expires_at=NULL WHERE id=?""",(generate_password_hash(new),uid))
        db.execute("UPDATE challenges SET status='expired',consumed_at=? WHERE user_id=?",(now(),uid))
        close_recovery(db,uid)
        notify(db,"system","账号安全","登录密码已重置，请使用新密码登录。",[uid],f"reset:{row['id']}")
        audit(db,"reset_password","user",uid)
    session.clear()
    return ok({"login_required":True})


@bp.post("/api/recovery/tickets")
def public_ticket():
    data=request.get_json()
    reason=data.get("reason")
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=500:
        raise BusinessError("USR01")
    secret=secrets.token_urlsafe(24)
    with transaction() as db:
        user=by_account(str(data.get("identifier","")).strip())
        if not user or not user["enabled"]:
            raise BusinessError("AUTH06")
        if db.execute("""SELECT 1 FROM tickets WHERE kind='recovery' AND applicant_id=?
                       AND state IN ('pending','supplement')""",(user["id"],)).fetchone():
            error=BusinessError("TKT01")
            error.message="该账号已有申请，请使用查询凭证查看进度"
            raise error
        tid=db.execute("""INSERT INTO tickets(kind,applicant_id,recovery_ref,scope,submitted_at,reason)
            VALUES('recovery',?,?,?,?,?)""",(user["id"],key(secret),ref(),now(),reason.strip())).lastrowid
    return ok(dict(id=tid,credential=secret,state="pending"),status=201)


@bp.post("/api/recovery/status")
@bp.post("/api/recovery/supplement")
@bp.post("/api/recovery/withdraw")
def public_progress():
    data=request.get_json()
    with transaction() as db:
        digest_ref=key(str(data.get("credential")))
        t=db.execute("""SELECT * FROM tickets WHERE kind='recovery'
                        AND recovery_ref IN (?,?)""",(digest_ref,"used:"+digest_ref)).fetchone()
        if not t:
            raise BusinessError("RES01")
        state=t["state"]
        result={}
        action=request.path.rsplit("/",1)[1]
        if action!="status":
            if state not in ("pending","supplement") or (action=="supplement" and state!="supplement"):
                raise BusinessError("TKT01")
            note=""
            if action=="withdraw":
                state="withdrawn"
                db.execute("UPDATE tickets SET state=?,closed_at=?,version=version+1 WHERE id=?",(state,now(),t["id"]))
            else:
                note=data.get("reason")
                if not isinstance(note,str) or not 1<=len(note.strip())<=500:
                    raise BusinessError("USR01",{"reason":"请填写补充说明"})
                state="pending"
                db.execute("""UPDATE tickets SET state=?,reason=reason||char(10)||?,version=version+1
                              WHERE id=?""",(state,note.strip(),t["id"]))
            db.execute("""INSERT INTO ticket_events(ticket_id,action,from_state,to_state,comment,created_at)
                          VALUES(?,?,?,?,?,?)""",(t["id"],action,t["state"],state,note,now()))
        elif state=="approved":
            if not db.execute("SELECT 1 FROM users WHERE id=? AND enabled=1",(t["applicant_id"],)).fetchone():
                raise BusinessError("AUTH06")
            if t["recovery_ref"].startswith("used:"):
                result["issued"]=True
            elif (t["closed_at"] or "")<=after(-86400):
                result["expired"]=True
            else:
                cid=issue(db,t["applicant_id"],"manual",ref())
                result=dict(challenge_id=cid,code=_mail[ref()][1])
                db.execute("UPDATE tickets SET recovery_ref='used:'||recovery_ref WHERE id=?",(t["id"],))
    return ok(dict(state=state,comment=t["comment"],**result))
