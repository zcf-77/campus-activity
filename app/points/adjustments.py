"""仅审核事务能追加差额，原结算与签到始终只读。"""
from flask import g

from app.accounts.reviews import may_handle, review_handlers
from app.common import clock, v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db
from . import bp


def calculate(db, ticket, data):
    aid = ticket["activity_id"]
    uid = ticket["applicant_id"]
    activity = db.execute("""SELECT a.*, s.id batch_id FROM activities a
        LEFT JOIN settlements s ON s.activity_id=a.id
        JOIN registrations r ON a.id=r.activity_id WHERE a.id=? AND r.student_id=?
        AND r.withdrawn_at IS NULL AND a.status='settled'""", (aid, uid)).fetchone()
    if not activity or not may_handle(dict(ticket, owner_id=activity["owner_id"])):
        raise BusinessError("AUTH03")
    target, comment = data.get("target"), data.get("comment")
    if (type(target) is not int or not 0 <= target <= activity["points"]
            or not isinstance(comment, str) or not 1 <= len(comment.strip()) <= 500):
        raise BusinessError("REQ01", {"target": f"应得积分需为 0～{activity['points']} 的整数，且须填写核实依据"})
    rows = [tuple(r) for r in db.execute("""SELECT id,amount FROM credit_ledger
               WHERE student_id=? AND activity_id=? ORDER BY id""", (uid, aid))]
    current = sum(amount for _, amount in rows)
    state = dict(ticket_id=ticket["id"], ticket_version=ticket["version"], activity_id=aid, student_id=uid, activity_version=activity["version"],
                 rows=rows, current=current, target=target, delta=target-current, comment=comment.strip(),
                 settlement_id=activity["batch_id"])
    return state


@bp.post("/api/admin/reviews/<int:id>/adjustment-preview")
@require("admin")
def adjustment_preview(id):
    db = get_db()
    ticket = db.execute("SELECT * FROM tickets WHERE kind='appeal' AND id=?", (id,)).fetchone()
    if not ticket or ticket["assignee_id"] not in (None, g.user["id"]):
        raise BusinessError("RES01")
    if ticket["state"] != "pending":
        raise BusinessError("TKT01")
    data = v2.payload()
    if data.keys() - {"target", "comment"}:
        raise BusinessError("REQ01")
    state = calculate(db, ticket, data)
    return ok(dict(current=state["current"], target=state["target"], delta=state["delta"],
                   preview_token=v2.preview(state)))


def adjust(db, ticket, data):
    state = calculate(db, ticket, data)
    v2.verify(data.get("preview_token"), state)
    delta = state["delta"]
    if delta:
        db.execute("""INSERT INTO point_records(kind,activity_id,student_id,amount,ticket_id,
                      credited_at,source_record_id,settlement_id,operator_id)
                      VALUES('adjustment',?,?,?,?,?,?,?,?)""",
                   (state["activity_id"], state["student_id"], delta, ticket["id"], clock.now(),
                    ticket["record_id"], state["settlement_id"], g.user["id"]))
    v2.audit(db, "adjustment", "activity", state["activity_id"],
             dict(ticket_id=ticket["id"], delta=delta, target=state["target"]))


review_handlers["appeal"] = adjust
