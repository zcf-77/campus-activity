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
EVENTS = {"submit": "提交申请", "apply":"提交申请", "claim":"认领办理", "supplement":"要求补充",
          "provide":"补交说明", "approve":"审核通过", "reject":"未通过", "withdraw":"撤回申请",
          "expire":"逾期结案", "release":"转回待认领"}

KINDS = {"permission": "权限申请", "recovery": "账号恢复", "makeup": "补签", "appeal": "积分申诉"}
STATES = {"pending": "待审核", "approved": "已通过", "rejected": "已拒绝",
          "supplement": "待补充", "expired": "逾期结案", "withdrawn": "已撤回"}
QUERY = """SELECT t.id,t.kind,t.applicant_id,t.activity_id,t.registration_id,t.record_id,t.assignee_id,
                  CASE WHEN t.kind='permission' THEN t.scope END AS scope,t.capability,t.state,t.reason,
                  t.comment,t.media_key IS NOT NULL AS attached,t.due_at,t.submitted_at,t.closed_at,t.version,
                  a.owner_id,a.title,u.name,u.account,u.student_no,u.college,h.name AS handler
           FROM tickets t JOIN users u ON t.applicant_id=u.id LEFT JOIN activities a ON t.activity_id=a.id
           LEFT JOIN users h ON h.id=t.assignee_id """


def supervisors(db, t):
    """跨院待办交由校级；单院活动仅允许该院有效业务授权接手。"""
    return {row[0] for row in db.execute("""
        SELECT DISTINCT u.id FROM users u JOIN grants p ON p.user_id=u.id
        WHERE u.enabled=1 AND u.id<>:applicant AND p.revoked_at IS NULL
          AND p.valid_from<=:stamp AND (p.valid_to IS NULL OR p.valid_to>:stamp)
          AND (p.capability='school' OR (
              p.capability='college' AND p.scope<>''
              AND EXISTS (SELECT 1 FROM activity_scopes WHERE activity_id=:aid AND college=p.scope)
              AND NOT EXISTS (SELECT 1 FROM activity_scopes WHERE activity_id=:aid AND college<>p.scope)
              AND EXISTS (SELECT 1 FROM users WHERE id=:applicant AND college=p.scope)
          ))
    """, dict(applicant=t["applicant_id"], aid=t["activity_id"], stamp=now()))}


def superior(t):
    return g.user["id"] in supervisors(get_db(), t)


def may_handle(t):
    uid = g.user["id"]
    if uid == t["applicant_id"]:
        return False
    if t["kind"] not in ("makeup","appeal"):
        return t["assignee_id"] in (None, uid) and can("system")
    if t["owner_id"] == uid:
        return t["assignee_id"] in (None, uid)
    return t["assignee_id"] == uid and superior(t)


def may_claim(t):
    if t["assignee_id"] == g.user["id"]:
        return False
    if t["kind"] not in ("makeup","appeal"):
        return may_handle(t)
    available = supervisors(get_db(), t)
    if t["assignee_id"] != t["owner_id"] and t["assignee_id"] in available:
        return False
    return t["owner_id"] == g.user["id"] or g.user["id"] in available


def eligible(t):
    if g.user["role"] != "admin" or t["applicant_id"] == g.user["id"]:
        return False
    if t["kind"] in ("makeup", "appeal"):
        return t["owner_id"] == g.user["id"] or superior(t)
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
    if action == "provide":
        handler = t["assignee_id"] or t["owner_id"]
        if handler and handler != t["applicant_id"]:
            notify(db, "system", "申请已补充", f"{KINDS[t['kind']]} #{tid} 已补充说明，请继续审核。",
                   [handler], f"ticket:provide:{tid}:{t['version']}", t["activity_id"])
    audit(db, action, "ticket", tid, {"state":state})
    return dict(id=tid, status=state, version=t["version"]+1)


def system_reviewers(db):
    stamp = now()
    return {r[0] for r in db.execute("""
        SELECT DISTINCT u.id FROM users u JOIN grants p ON p.user_id=u.id
        WHERE u.role='admin' AND u.enabled=1 AND p.capability='system'
          AND p.revoked_at IS NULL AND p.valid_from<=? AND (p.valid_to IS NULL OR p.valid_to>?)
    """, (stamp, stamp))}


def reassign_invalid(db):
    """失效认领退回负责人或系统审核队列，保留原办理进度。"""
    admins = system_reviewers(db)
    for t in db.execute(QUERY+""" WHERE t.state IN ('pending','supplement')
            AND t.assignee_id IS NOT NULL AND (t.kind IN ('permission','recovery')
            OR t.assignee_id<>a.owner_id)""").fetchall():
        system = t["kind"] in ("permission","recovery")
        available = admins - {t["applicant_id"]} if system else supervisors(db,t)
        if t["assignee_id"] in available:
            continue
        tid = t["id"]
        db.execute("UPDATE tickets SET assignee_id=NULL,version=version+1 WHERE id=?", (tid,))
        comment = "办理人权限已变更，转回待认领" if system else "办理人权限已变更，转回负责人"
        db.execute("""INSERT INTO ticket_events(ticket_id,actor_id,action,from_state,to_state,comment,created_at)
                    VALUES(?,NULL,'release',?,?,?,?)""",
                   (tid,t["state"],t["state"],comment,now()))
        recipients = sorted(available) if system else [t["owner_id"]]
        if recipients:
            subject = KINDS[t["kind"]] if system else f"《{t['title']}》{KINDS[t['kind']]}申请"
            notify(db, "system", "申请已转回", f"请跟进{subject} #{tid}。",
                   recipients, f"ticket:release:{tid}:{t['version']}", t["activity_id"])
        audit(db,"release","ticket",tid,dict(previous=t["assignee_id"],owner=t["owner_id"]))


def pending_count(db, uid):
    """工作台和审核中心共享待我处理口径，含当前可认领的事项。"""
    if uid != g.user["id"] or g.user["role"] != "admin":
        raise BusinessError("AUTH03")
    if db.in_transaction:
        reassign_invalid(db)
    else:
        with transaction() as tx:
            reassign_invalid(tx)
    return sum(eligible(t) and (may_handle(t) or may_claim(t))
               for t in db.execute(QUERY+" WHERE t.state='pending'"))


def expire_makeups(db, activity_id=None):
    sql = QUERY+""" WHERE t.kind='makeup' AND t.state='supplement' AND t.due_at<=?
                  AND (? IS NULL OR t.activity_id=?)"""
    if not db.in_transaction:
        if db.execute(sql, (now(),activity_id,activity_id)).fetchone():
            with transaction() as locked:
                expire_makeups(locked, activity_id)
        return
    for t in db.execute(sql, (now(),activity_id,activity_id)).fetchall():
        change(db, t, "expire", "expired", "补充时间已过。结算后如未到账，请在七天内从我的活动提交积分申诉。", None)


def deadlines(db):
    expire_makeups(db)
    reassign_invalid(db)
    for t in db.execute(QUERY+" WHERE t.state='pending' AND t.submitted_at<=?", (after(-86400),)).fetchall():
        latest = db.execute("""SELECT id,created_at FROM ticket_events WHERE ticket_id=?
                             AND action='provide' ORDER BY id DESC LIMIT 1""", (t["id"],)).fetchone()
        since = latest["created_at"] if latest else t["submitted_at"]
        if since > after(-86400):
            continue
        suffix = f":{latest['id']}" if latest else ""
        who = t["assignee_id"] or t["owner_id"]
        for level in (1,2):
            if level == 2 and since > after(-172800):
                continue
            if level == 1 and who:
                ids = [who]
            elif t["kind"] in ("makeup","appeal"):
                ids = sorted(supervisors(db,t) - {who})
            else:
                ids = sorted(system_reviewers(db) - {t["applicant_id"]})
            if ids:
                notify(db, "system", "待办提醒" if level == 1 else "超时待办",
                       f"{KINDS[t['kind']]} #{t['id']} 已等待 {level*24} 小时",
                       ids, f"ticket:alert:{t['id']}:{level}{suffix}")


def ticket_filters(args, admin):
    valid = {"q", "activity_id", "kind", "state", "id"}
    if admin:
        from app.checkins.exports import dates
        valid.update({"from_date","to_date","college","tab"})
        dates(args)
    if (args.keys() - valid or len(args.get("q","")) > 100 or len(args.get("college","")) > 100
            or args.get("tab","all") not in ("mine", "supplement", "closed", "all")
            or (args.get("kind") and args["kind"] not in KINDS)
            or (args.get("state") and args["state"] not in {*STATES, "open"})):
        raise BusinessError("REQ04")
    for field in ("id","activity_id"):
        raw = args.get(field, "")
        if raw and (not raw.isascii() or not raw.isdecimal() or len(raw)>19 or int(raw)<1):
            raise BusinessError("REQ04")


def matches(t, admin, args):
    if any(args.get(k) and args[k] != str(t[k]) for k in ("kind","id","activity_id")):
        return False
    state = args.get("state")
    if state == "open":
        if t["state"] not in ("pending","supplement"):
            return False
    elif state and state != t["state"]:
        return False
    text = [t["title"], KINDS[t["kind"]], CAPS.get(t["capability"]), t["scope"], str(t["id"])]
    if admin:
        text.extend([t["name"],t["account"],t["student_no"]])
        if args.get("college") and t["college"] != args["college"]:
            return False
        if not args.get("from_date","") <= t["submitted_at"][:10] <= (args.get("to_date") or "9999-12-31"):
            return False
        tab = args.get("tab")
        if tab == "mine" and not (t["state"] == "pending" and (may_handle(t) or may_claim(t))):
            return False
        if tab == "supplement" and t["state"] != "supplement":
            return False
        if tab == "closed" and t["state"] in ("pending","supplement"):
            return False
    q = args.get("q","").strip().casefold()
    return not q or any(q in str(s).casefold() for s in text if s)


@bp.get("/admin/reviews")
@bp.get("/api/admin/reviews")
@bp.get("/me/tickets")
@bp.get("/api/me/tickets")
def list_tickets():
    admin = "/admin/" in request.path
    if admin and g.user["role"] != "admin":
        raise BusinessError("AUTH03")
    ticket_filters(request.args,admin)
    with transaction() as db:
        deadlines(db)
        items, departments = [], set()
        settlement_id = None
        aid = request.args.get("activity_id")
        if admin and aid and request.args.get("kind") == "makeup" and db.execute(
                "SELECT id FROM activities WHERE id=? AND owner_id=? AND status='published'",
                (aid,g.user["id"])).fetchone():
            settlement_id = int(aid)
        for row in db.execute(QUERY+" ORDER BY t.id DESC"):
            if not (eligible(row) if admin else row["applicant_id"] == g.user["id"]):
                continue
            if admin and row["college"]:
                departments.add(row["college"])
            if not matches(row,admin,request.args):
                continue
            t = dict(row)
            if not admin:
                t.pop("college")
                t.pop("student_no")
            if admin:
                t["may_claim"] = may_claim(t)
                t["may_handle"] = may_handle(t)
                if t["registration_id"]:
                    participation = db.execute("""
                        SELECT r.registered_at,c.checked_at,c.method,a.points,
                               coalesce((SELECT sum(amount) FROM credit_ledger p WHERE
                                  p.activity_id=r.activity_id AND p.student_id=r.student_id),0) AS balance
                        FROM registrations r JOIN activities a ON a.id=r.activity_id
                        LEFT JOIN checkins c ON c.registration_id=r.id WHERE r.id=?
                    """, (t["registration_id"],)).fetchone()
                    if participation:
                        t.update(dict(participation))
            t["events"] = [dict(e) for e in db.execute("""SELECT e.action,e.created_at,e.comment,e.to_state,
                u.name AS actor FROM ticket_events e LEFT JOIN users u ON e.actor_id=u.id
                WHERE e.ticket_id=? ORDER BY e.id""", (t["id"],))]
            items.append(t)
        if request.path.startswith("/api/"):
            return ok(dict(items=items))
    return render_template("accounts/reviews.html", items=items, admin=admin, kinds=KINDS, states=STATES, events=EVENTS,
                               departments=sorted(departments), tab=request.args.get("tab","all"),settlement_id=settlement_id,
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
        reassign_invalid(db)
        t = ticket(db,tid,admin)
        def execute():
            if type(data.get("version")) != int or t["version"] != data["version"]:
                error = BusinessError("REV01")
                error.message = "该申请已更新，请刷新页面后核对"
                raise error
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
            if not (may_claim(t) if verb == "claim" else may_handle(t)):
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
