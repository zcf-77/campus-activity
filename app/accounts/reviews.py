from flask import current_app, g, render_template, request, send_from_directory

from app.auth.devices import after
from app.common.clock import now
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import audit, notify, once, payload
from app.db import get_db, transaction
from . import bp
from .admins import CAPS, grant
from .policy import can

review_handlers = {}
KINDS = {"permission": "权限申请", "recovery": "账号恢复", "makeup": "补签", "appeal": "积分申诉"}
STATES = {"pending": "待审核", "approved": "已通过", "rejected": "已拒绝",
          "supplement": "待补充", "expired": "逾期结案", "withdrawn": "已撤回"}
QUERY = """SELECT t.id,t.kind,t.applicant_id,t.activity_id,t.registration_id,t.record_id,t.assignee_id,
                  CASE WHEN t.kind='permission' THEN t.scope END AS scope,t.capability,t.state,t.reason,
                  t.comment,t.media_key IS NOT NULL AS attached,t.due_at,t.submitted_at,t.closed_at,t.version,
                  a.owner_id,a.title,u.name,u.account,h.name AS handler
           FROM tickets t JOIN users u ON t.applicant_id=u.id LEFT JOIN activities a ON t.activity_id=a.id
           LEFT JOIN users h ON h.id=t.assignee_id """


def eligible(t):
    if g.user["role"] != "admin" or t["applicant_id"] == g.user["id"]:
        return False
    if t["kind"] in ("makeup", "appeal"):
        return t["owner_id"] == g.user["id"]
    return can("system")


def ticket(db, tid, admin):
    t = db.execute(QUERY+" WHERE t.id=?", (tid,)).fetchone()
    if not t or not (eligible(t) if admin else t["applicant_id"] == g.user["id"]):
        raise BusinessError("RES01")
    return dict(t)


def change(db, t, action, state, note, actor):
    tid = t["id"]
    closed = None if state in ("pending", "supplement") else now()
    due = after(86400) if state == "supplement" and t["kind"] == "makeup" else None
    db.execute("""UPDATE tickets SET state=?,comment=?,due_at=?,closed_at=?,version=version+1
                  WHERE id=?""", (state, note, due, closed, tid))
    db.execute("""INSERT INTO ticket_events(ticket_id,actor_id,action,from_state,to_state,comment,created_at)
                  VALUES(?,?,?,?,?,?,?)""", (tid, actor, action, t["state"], state, note, now()))
    if actor != t["applicant_id"]:
        notify(db, "system", KINDS[t["kind"]]+" · "+STATES[state], note or "请在我的申请中查看进度",
               [t["applicant_id"]], f"ticket:{tid}:{t['version']}", t["activity_id"])
    audit(db, action, "ticket", tid, {"state":state})
    return dict(id=tid, status=state, version=t["version"]+1)


def deadlines(db):
    for t in db.execute(QUERY+" WHERE t.state='supplement' AND t.due_at<=?", (now(),)).fetchall():
        change(db, t, "expire", "expired", "补充时间已过", None)
    for t in db.execute(QUERY+" WHERE t.state='pending' AND t.submitted_at<=?", (after(-86400),)).fetchall():
        who = t["assignee_id"] or t["owner_id"]
        for level in (1,2):
            if level == 2 and t["submitted_at"] > after(-172800):
                continue
            ids = [who] if level == 1 and who else [r[0] for r in db.execute(
                """SELECT DISTINCT u.id FROM users u JOIN grants g ON u.id=g.user_id
                   WHERE u.enabled=1 AND u.id<>? AND g.capability='system' AND g.revoked_at IS NULL
                   AND g.valid_from<=? AND (g.valid_to IS NULL OR g.valid_to>?)""",
                (t["applicant_id"], now(), now()))]
            if ids:
                notify(db, "system", "待办提醒" if level == 1 else "超时待办",
                       f"{KINDS[t['kind']]} #{t['id']} 已等待 {level*24} 小时",
                       ids, f"ticket:alert:{t['id']}:{level}")


@bp.get("/admin/reviews")
@bp.get("/api/admin/reviews")
@bp.get("/me/tickets")
@bp.get("/api/me/tickets")
def list_tickets():
    admin = "/admin/" in request.path
    if admin and g.user["role"] != "admin":
        raise BusinessError("AUTH03")
    with transaction() as db:
        deadlines(db)
        items = []
        for row in db.execute(QUERY+" ORDER BY t.id DESC"):
            if not (eligible(row) if admin else row["applicant_id"] == g.user["id"]):
                continue
            if any(request.args.get(k) and request.args[k] != str(row[k]) for k in ("kind","state","id")):
                continue
            t = dict(row)
            t["events"] = [dict(e) for e in db.execute("""SELECT action,created_at,comment,to_state
                FROM ticket_events WHERE ticket_id=? ORDER BY id""", (t["id"],))]
            items.append(t)
        if request.path.startswith("/api/"):
            return ok(dict(items=items))
    return render_template("accounts/reviews.html", items=items, admin=admin, kinds=KINDS, states=STATES,
                               caps=CAPS, colleges=db.execute("SELECT name FROM units WHERE kind='college' AND enabled=1").fetchall())


@bp.get("/api/me/tickets/<int:tid>/media")
def attachment(tid):
    row = get_db().execute(QUERY+" WHERE t.id=?", (tid,)).fetchone()
    if not row or not row["attached"] or not (row["applicant_id"] == g.user["id"] or eligible(row)):
        raise BusinessError("RES01")
    name = get_db().execute("SELECT media_key FROM tickets WHERE id=?", (tid,)).fetchone()[0]
    return send_from_directory(current_app.config["MEDIA_ROOT"], name, mimetype="image/jpeg")


def note(data, key="reason", required=True):
    s = data.get(key, "")
    if not isinstance(s,str) or len(s)>500 or (required and not s.strip()):
        raise BusinessError("REQ01", {key:"请填写 1 至 500 字说明"})
    return s.strip()


@bp.post("/api/me/tickets")
def apply_permission():
    data = payload()
    uid = g.user["id"]
    cap = data.get("capability")
    scope = data.get("scope") if cap == "college" else ""
    if g.user["role"] != "admin":
        raise BusinessError("AUTH03")
    if not isinstance(cap,str) or cap not in CAPS or not isinstance(scope,str):
        raise BusinessError("USR01")
    with transaction() as db:
        def create():
            if cap == "college" and not db.execute(
                    "SELECT id FROM units WHERE kind='college' AND name=? AND enabled=1",(scope,)).fetchone():
                raise BusinessError("USR01")
            if can(cap, scope) or db.execute("""SELECT 1 FROM tickets WHERE kind='permission' AND
                    applicant_id=? AND capability=? AND scope=? AND state IN ('pending','supplement')""",
                    (uid,cap,scope)).fetchone():
                raise BusinessError("REV01")
            tid = db.execute("""INSERT INTO tickets(kind,applicant_id,capability,scope,submitted_at,reason)
                          VALUES('permission',?,?,?,?,?)""",(uid,cap,scope,now(),note(data))).lastrowid
            audit(db, "apply", "ticket", tid)
            return dict(id=tid,status="pending")
        return ok(once(db,"permission",data,create))


@bp.post("/api/me/tickets/<int:tid>/withdraw")
@bp.post("/api/me/tickets/<int:tid>/supplement")
@bp.post("/api/admin/reviews/<int:tid>/decision")
@bp.post("/api/admin/reviews/<int:tid>/claim")
def decide(tid):
    admin = "/admin/" in request.path
    data = payload()
    uid = g.user["id"]
    verb = request.path.split("/")[-1]
    with transaction() as db:
        t = ticket(db,tid,admin)
        def execute():
            if type(data.get("version")) != int or t["version"] != data["version"]:
                raise BusinessError("REV01")
            state = t["state"]
            if state not in ("pending","supplement") or (t["due_at"] and t["due_at"]<=now()):
                raise BusinessError("TKT01")
            if verb == "withdraw":
                return change(db,t,"withdraw","withdrawn","",uid)
            if verb == "supplement" and state == "supplement":
                reason = note(data)
                db.execute("UPDATE tickets SET reason=reason||char(10)||? WHERE id=?", (reason,tid))
                return change(db,t,"provide","pending",reason,uid)
            if not admin or state != "pending":
                raise BusinessError("TKT01")
            if t["assignee_id"] not in (None,uid,t["owner_id"]) and t["owner_id"] != uid:
                raise BusinessError("AUTH03")
            db.execute("UPDATE tickets SET assignee_id=? WHERE id=?", (uid,tid))
            if verb == "claim":
                return change(db,t,"claim","pending","已认领",uid)
            action = data.get("action")
            if action not in ("approve","reject","supplement"):
                raise BusinessError("REQ01")
            comment = note(data,"comment",action != "approve")
            if action == "approve":
                if t["kind"] == "permission":
                    grant(db,t["applicant_id"],t)
                elif t["kind"] != "recovery":
                    if t["kind"] not in review_handlers:
                        raise BusinessError("TKT01")
                    review_handlers[t["kind"]](db,t,data)
            return change(db,t,action,dict(approve="approved",reject="rejected",supplement="supplement")[action],comment,uid)
        return ok(once(db,"review",data,execute))
